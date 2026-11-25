"""Migraciones idempotentes al arrancar (Postgres).

1. Agrega columnas nuevas a tablas existentes (create_all no altera tablas).
2. Rellena hora_servidor, origen y la cadena de hashes de checadas antiguas.
3. Crea triggers que impiden UPDATE y DELETE en las tablas de evidencia.

Para un reinicio de demo (seed --reset) se usa `SET session_replication_role = replica`,
que solo puede ejecutar un superusuario de Postgres y desactiva los triggers en esa sesión.
En producción la app debe conectarse con un rol que no sea superusuario ni dueño de las tablas.
"""
from sqlalchemy import text

from . import models, integridad

TABLAS_SOLO_INSERCION = ["registros", "correcciones", "acuerdos_empleado", "revisiones_hora", "checadas_sin_empleado"]

COLUMNAS = [
    ("areas", "sucursal", "VARCHAR"),
    ("registros", "hora_dispositivo", "TIMESTAMP"),
    ("registros", "hora_servidor", "TIMESTAMP"),
    ("registros", "desfase_segundos", "INTEGER"),
    ("registros", "diferida", "BOOLEAN DEFAULT FALSE"),
    ("registros", "origen", "VARCHAR"),
    ("registros", "payload_crudo", "TEXT"),
    ("registros", "secuencia", "BIGINT"),
    ("registros", "hash_anterior", "VARCHAR(64)"),
    ("registros", "hash", "VARCHAR(64)"),
]

TRIGGER_FN = """
CREATE OR REPLACE FUNCTION checador_solo_insercion() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'La tabla % es de solo insercion: las checadas y su bitacora no se modifican ni se borran. Usa una correccion.', TG_TABLE_NAME
    USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;
"""


def migrar(engine):
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as cx:
        cx.execute(text("CREATE SEQUENCE IF NOT EXISTS registros_secuencia_seq"))
        for tabla, col, tipo in COLUMNAS:
            cx.execute(text(f"ALTER TABLE {tabla} ADD COLUMN IF NOT EXISTS {col} {tipo}"))
        cx.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_registros_secuencia ON registros (secuencia)"))

    _rellenar_cadena(engine)

    with engine.begin() as cx:
        cx.execute(text(TRIGGER_FN))
        for t in TABLAS_SOLO_INSERCION:
            cx.execute(text(f"DROP TRIGGER IF EXISTS {t}_solo_insercion ON {t}"))
            cx.execute(text(
                f"CREATE TRIGGER {t}_solo_insercion BEFORE UPDATE OR DELETE ON {t} "
                f"FOR EACH ROW EXECUTE FUNCTION checador_solo_insercion()"
            ))
            cx.execute(text(f"DROP TRIGGER IF EXISTS {t}_sin_truncate ON {t}"))
            cx.execute(text(
                f"CREATE TRIGGER {t}_sin_truncate BEFORE TRUNCATE ON {t} "
                f"FOR EACH STATEMENT EXECUTE FUNCTION checador_solo_insercion()"
            ))


def _rellenar_cadena(engine):
    """Encadena checadas que no tienen hash (las que existían antes de esta versión)."""
    from sqlalchemy.orm import Session
    with Session(engine) as db:
        pendientes = db.query(models.Registro.tenant_id).filter(models.Registro.hash.is_(None)).distinct().all()
        if not pendientes:
            return
        db.execute(text("SET LOCAL session_replication_role = replica"))
        for (tenant_id,) in pendientes:
            anterior = integridad._ultimo_hash(db, tenant_id)
            filas = (
                db.query(models.Registro)
                .filter(models.Registro.tenant_id == tenant_id, models.Registro.hash.is_(None))
                .order_by(models.Registro.timestamp_checada.asc())
                .all()
            )
            for r in filas:
                if r.secuencia is None:
                    r.secuencia = integridad._siguiente_secuencia(db)
                if r.hora_dispositivo is None:
                    r.hora_dispositivo = r.timestamp_checada
                if r.hora_servidor is None:
                    r.hora_servidor = r.timestamp_checada
                    r.desfase_segundos = 0
                r.origen = r.origen or "migrado"  # sin hora real del servidor: se marca para que se note
                r.diferida = bool(r.diferida)
                r.hash_anterior = anterior
                r.hash = integridad.calcular_hash(anterior, r)
                anterior = r.hash
            db.flush()
        db.commit()
        print(f"[migraciones] Cadena de integridad creada para {len(pendientes)} tenant(s)")
