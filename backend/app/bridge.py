import hmac
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from datetime import datetime
from sqlalchemy.orm import Session

from . import models, database, config, integridad, dispositivos

# Router para la integración con el Puente Local (Bridge)
router = APIRouter(prefix="/api/v1/bridge", tags=["bridge"])

# Esquema para registros individuales enviados desde el bridge
class BridgeRecord(BaseModel):
    user_id: str # ID del reloj (id_reloj)
    timestamp: datetime
    punch: Optional[str] = None # Tipo de checada si el reloj lo envía

# Esquema para el payload de sincronización masiva
class BridgeSyncRequest(BaseModel):
    sn: str # Serial Number del dispositivo físico
    records: List[BridgeRecord]
    hora_reloj: Optional[datetime] = None  # hora actual del reloj al sincronizar: mide cuánto se desvía

@router.post("/sync")
async def bridge_sync(payload: BridgeSyncRequest, request: Request, db: Session = Depends(database.get_db),
                      x_bridge_token: Optional[str] = Header(default=None)):
    """
    Endpoint para que el script bridge local suba datos cacheados.
    Permite resiliencia ante caídas de internet en el sitio del cliente.
    Requiere el header X-Bridge-Token (BRIDGE_TOKEN en .env). Sin token configurado, el bridge está apagado.
    """
    if not config.BRIDGE_TOKEN or not x_bridge_token or not hmac.compare_digest(x_bridge_token, config.BRIDGE_TOKEN):
        raise HTTPException(status_code=401, detail="Token de bridge inválido o bridge deshabilitado")
    hora_llegada = integridad.ahora_servidor()
    disp = dispositivos.registrar_contacto(db, payload.sn, "bridge", request.client.host if request.client else None,
                                           checada=bool(payload.records))
    if not dispositivos.acepta_checadas(disp):
        db.commit()  # queda el alta pendiente; el bridge conserva su caché y reintenta
        raise HTTPException(status_code=403, detail="Reloj sin autorizar: autorízalo en Relojes y hora")
    if payload.hora_reloj:
        disp.desfase_estimado_seg = round((hora_llegada - payload.hora_reloj.replace(tzinfo=None)).total_seconds())
        disp.desfase_medido_en = hora_llegada
        dispositivos.quiza_ajustar_hora(db, disp)

    count = 0
    for record in payload.records:
        empleado = db.query(models.Empleado).filter(models.Empleado.tenant_id == disp.tenant_id,
                                                     models.Empleado.id_reloj == record.user_id).first()
        if not empleado or not empleado.activo:
            print(f"Bridge Sync: Empleado con id_reloj {record.user_id} no encontrado.")
            continue
        reg = integridad.registrar_checada(
            db, empleado, record.timestamp.replace(tzinfo=None), record.punch or "0", payload.sn, "bridge",
            payload_crudo=f"{record.user_id}\t{record.timestamp.isoformat()}\t{record.punch or ''}",
            hora_srv=hora_llegada,
        )
        if reg:
            count += 1

    ajustar = bool(disp.ajuste_pendiente)
    disp.ajuste_pendiente = False
    db.commit()
    # Con ajustar_hora=true el bridge pone en el reloj la hora del servidor (hora local de la zona configurada)
    return {"status": "success", "processed": count, "hora_servidor": integridad.ahora_servidor().isoformat(),
            "ajustar_hora": ajustar}
