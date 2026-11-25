import React, { useCallback, useEffect, useState } from 'react';
import { ShieldCheck, ShieldAlert, RefreshCw, PlusCircle, Link2 } from 'lucide-react';
import api from '../api';
import CorreccionModal from '../components/CorreccionModal';
import { Badge, TENANT_ID, tarjeta, btnPrimario, btnSecundario, fmtFechaHora } from '../components/ui';

const ACCION = {
  ALTA: { tono: 'azul', txt: 'Alta (olvido)' },
  MODIFICA: { tono: 'ambar', txt: 'Corrección' },
  ANULA: { tono: 'rojo', txt: 'Anulación' },
};

export default function AuditoriaView({ user }) {
  const [verif, setVerif] = useState(null);
  const [verificando, setVerificando] = useState(false);
  const [correcciones, setCorrecciones] = useState([]);
  const [empleados, setEmpleados] = useState([]);
  const [alta, setAlta] = useState(false);
  const puedeCorregir = ['ROOT', 'ADMIN', 'RRHH'].includes(user.rol);

  const verificar = useCallback(async () => {
    setVerificando(true);
    try {
      const r = await api.get('/auditoria/verificar', { params: { tenant_id: TENANT_ID } });
      setVerif(r.data);
    } finally {
      setVerificando(false);
    }
  }, []);

  const cargar = useCallback(async () => {
    const [c, e] = await Promise.all([
      api.get('/auditoria/correcciones', { params: { tenant_id: TENANT_ID } }),
      api.get('/empleados', { params: { tenant_id: TENANT_ID } }),
    ]);
    setCorrecciones(c.data);
    setEmpleados(e.data);
  }, []);

  useEffect(() => { verificar(); cargar(); }, [verificar, cargar]);

  const integra = verif?.integra;

  return (
    <div className="space-y-6">
      <div className={`${tarjeta} p-6`}>
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-5">
          <div className="flex gap-4">
            <div className={`w-14 h-14 shrink-0 rounded-2xl flex items-center justify-center ${verif == null ? 'bg-obsidian-800 text-obsidian-400' : integra ? 'bg-emerald-500/10 text-emerald-500' : 'bg-red-500/10 text-red-500'}`}>
              {integra === false ? <ShieldAlert size={28} /> : <ShieldCheck size={28} />}
            </div>
            <div>
              <h1 className="text-2xl font-extrabold text-obsidian-50 tracking-tight">
                {verif == null ? 'Verificando registros…' : integra ? 'Registros íntegros' : 'Se detectó una alteración'}
              </h1>
              <p className="text-obsidian-400 text-sm mt-1 max-w-2xl">
                Cada checada guarda la huella digital (SHA-256) de la anterior. Si alguien modifica, borra o inserta una checada directamente
                en la base de datos, la cadena se rompe y aquí se ve. La base además bloquea cualquier modificación o borrado.
              </p>
              {verif && !integra && (
                <p className="mt-3 text-sm font-semibold text-red-500">Secuencia {verif.secuencia}: {verif.problema}</p>
              )}
            </div>
          </div>
          <button onClick={verificar} disabled={verificando} className={`${btnSecundario} inline-flex items-center gap-2 shrink-0`}>
            <RefreshCw size={15} className={verificando ? 'animate-spin' : ''} /> Verificar ahora
          </button>
        </div>
        {verif && (
          <div className="mt-5 grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-800">
              <p className="text-[11px] text-obsidian-400 uppercase tracking-wider font-semibold">Checadas verificadas</p>
              <p className="font-mono tabular-nums text-xl font-bold text-obsidian-50 mt-1">{verif.total?.toLocaleString('es-MX')}</p>
            </div>
            <div className="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-800">
              <p className="text-[11px] text-obsidian-400 uppercase tracking-wider font-semibold">Correcciones en bitácora</p>
              <p className="font-mono tabular-nums text-xl font-bold text-sky-500 mt-1">{verif.correcciones}</p>
            </div>
            <div className="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-800" title="Llegaron con más retraso del permitido: el reloj estuvo sin internet. Se usó la hora del reloj y quedan marcadas.">
              <p className="text-[11px] text-obsidian-400 uppercase tracking-wider font-semibold">Checadas diferidas</p>
              <p className="font-mono tabular-nums text-xl font-bold text-amber-500 mt-1">{verif.diferidas}</p>
            </div>
            <div className="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-800 min-w-0">
              <p className="text-[11px] text-obsidian-400 uppercase tracking-wider font-semibold flex items-center gap-1"><Link2 size={11} /> Último eslabón</p>
              <p className="font-mono text-xs text-obsidian-200 mt-2 truncate" title={verif.ultimo_hash}>{verif.ultimo_hash || '—'}</p>
            </div>
          </div>
        )}
      </div>

      <div className={`${tarjeta} overflow-hidden`}>
        <div className="p-5 border-b border-obsidian-800 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-obsidian-50">Bitácora de correcciones</h2>
            <p className="text-xs text-obsidian-400 mt-0.5">Valor original, valor nuevo, quién autorizó, cuándo y por qué. No se puede editar ni borrar.</p>
          </div>
          {puedeCorregir && (
            <button onClick={() => setAlta(true)} className={`${btnPrimario} inline-flex items-center gap-2`}>
              <PlusCircle size={16} /> Agregar checada olvidada
            </button>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-obsidian-950/60 text-obsidian-400 text-xs font-semibold border-b border-obsidian-800">
              <tr>
                <th className="px-5 py-3">Registrada</th>
                <th className="px-5 py-3">Acción</th>
                <th className="px-5 py-3">Trabajador</th>
                <th className="px-5 py-3">Antes</th>
                <th className="px-5 py-3">Después</th>
                <th className="px-5 py-3">Motivo</th>
                <th className="px-5 py-3">Autorizó</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-800/70">
              {correcciones.length === 0 ? (
                <tr><td colSpan={7} className="px-6 py-10 text-center text-obsidian-400">Sin correcciones registradas.</td></tr>
              ) : correcciones.map((c) => (
                <tr key={c.id} className="align-top hover:bg-obsidian-950/50">
                  <td className="px-5 py-3 font-mono text-xs text-obsidian-300 whitespace-nowrap">{fmtFechaHora(c.fecha)}</td>
                  <td className="px-5 py-3"><Badge tono={ACCION[c.accion]?.tono}>{ACCION[c.accion]?.txt || c.accion}</Badge></td>
                  <td className="px-5 py-3"><p className="font-semibold text-obsidian-50">{c.empleado}</p><p className="text-xs text-obsidian-400">#{c.id_reloj}</p></td>
                  <td className="px-5 py-3 font-mono text-xs whitespace-nowrap">{c.valor_anterior ? <span className="line-through text-obsidian-400">{fmtFechaHora(c.valor_anterior)}<br />{c.tipo_anterior}</span> : '—'}</td>
                  <td className="px-5 py-3 font-mono text-xs whitespace-nowrap text-obsidian-50">{c.valor_nuevo ? <>{fmtFechaHora(c.valor_nuevo)}<br />{c.tipo_nuevo}</> : c.accion === 'ANULA' ? <span className="text-red-500">No cuenta</span> : '—'}</td>
                  <td className="px-5 py-3 text-xs text-obsidian-200 max-w-sm">{c.motivo}</td>
                  <td className="px-5 py-3 text-xs text-obsidian-300">{c.autorizado_por}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {alta && <CorreccionModal modo="alta" empleados={empleados} onClose={() => setAlta(false)} onDone={() => { cargar(); verificar(); }} />}
    </div>
  );
}
