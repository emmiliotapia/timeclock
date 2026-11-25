import React, { useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import api from '../api';
import { Modal, inputCls, labelCls, btnPrimario, btnSecundario, TIPOS, errorDe, TENANT_ID } from './ui';

const aLocal = (v) => {
  if (!v) return '';
  const d = new Date(v);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

/**
 * modo: 'corregir' | 'anular' | 'alta'
 * registro: checada a corregir/anular (con nombre_empleado, timestamp_checada, tipo_registro)
 * empleados: lista para el modo 'alta'
 */
export default function CorreccionModal({ modo, registro, empleados = [], onClose, onDone }) {
  const [form, setForm] = useState({
    timestamp: aLocal(registro?.timestamp_checada),
    tipo: registro?.tipo_registro || '0',
    empleado_id: '',
    motivo: '',
  });
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);

  const titulos = {
    corregir: 'Corregir checada',
    anular: 'Anular checada',
    alta: 'Agregar checada olvidada',
  };

  const enviar = async (e) => {
    e.preventDefault();
    setError('');
    if (form.motivo.trim().length < 10) {
      setError('Escribe el motivo (mínimo 10 caracteres). Queda en la bitácora y en los reportes.');
      return;
    }
    setEnviando(true);
    try {
      if (modo === 'corregir') {
        await api.post(`/registros/${registro.id}/corregir`, {
          timestamp_checada: form.timestamp ? `${form.timestamp}:00` : null,
          tipo_registro: form.tipo,
          motivo: form.motivo.trim(),
        });
      } else if (modo === 'anular') {
        await api.post(`/registros/${registro.id}/anular`, { motivo: form.motivo.trim() });
      } else {
        await api.post('/registros/alta', {
          tenant_id: TENANT_ID,
          empleado_id: form.empleado_id,
          timestamp_checada: `${form.timestamp}:00`,
          tipo_registro: form.tipo,
          motivo: form.motivo.trim(),
        });
      }
      onDone?.();
      onClose();
    } catch (err) {
      setError(errorDe(err, 'No se pudo registrar la corrección'));
    } finally {
      setEnviando(false);
    }
  };

  return (
    <Modal title={titulos[modo]} subtitle={registro?.nombre_empleado} onClose={onClose}>
      <form onSubmit={enviar} className="space-y-4">
        <div className="flex gap-2.5 p-3 rounded-xl bg-sky-500/10 border border-sky-500/20 text-xs text-obsidian-200">
          <ShieldCheck size={16} className="text-sky-500 shrink-0 mt-0.5" />
          <p>
            La checada original <b>no se borra ni se modifica</b>. Se guarda tu corrección con el motivo, tu usuario y la hora del servidor,
            y aparece en los reportes de inspección.
          </p>
        </div>

        {modo === 'alta' && (
          <div>
            <label className={labelCls}>Trabajador</label>
            <select required className={inputCls} value={form.empleado_id} onChange={(e) => setForm({ ...form, empleado_id: e.target.value })}>
              <option value="">Selecciona…</option>
              {empleados.filter((e) => e.activo).map((e) => (
                <option key={e.id} value={e.id}>{e.nombre_completo} · #{e.id_reloj}</option>
              ))}
            </select>
          </div>
        )}

        {modo !== 'anular' && (
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls}>Fecha y hora</label>
              <input type="datetime-local" required className={`${inputCls} font-mono tabular-nums`} value={form.timestamp}
                onChange={(e) => setForm({ ...form, timestamp: e.target.value })} />
            </div>
            <div>
              <label className={labelCls}>Tipo</label>
              <select className={inputCls} value={form.tipo} onChange={(e) => setForm({ ...form, tipo: e.target.value })}>
                {Object.entries(TIPOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </div>
          </div>
        )}

        {modo === 'anular' && registro && (
          <p className="text-sm text-obsidian-300">
            Checada del <b className="font-mono">{new Date(registro.timestamp_checada).toLocaleString('es-MX')}</b> ({TIPOS[registro.tipo_registro]}).
            Dejará de contar para la jornada.
          </p>
        )}

        <div>
          <label className={labelCls}>Motivo (obligatorio)</label>
          <textarea required rows={3} maxLength={500} className={inputCls} value={form.motivo}
            placeholder="Ej.: El trabajador olvidó checar su salida; su jefe confirma la hora por la bitácora de turno."
            onChange={(e) => setForm({ ...form, motivo: e.target.value })} />
          <p className="text-[11px] text-obsidian-500 mt-1">{form.motivo.trim().length}/500 · mínimo 10</p>
        </div>

        {error && <p className="text-sm text-red-500 font-medium" role="alert">{error}</p>}

        <div className="flex gap-3 pt-1">
          <button type="button" onClick={onClose} className={`flex-1 ${btnSecundario}`}>Cancelar</button>
          <button type="submit" disabled={enviando} className={`flex-1 ${btnPrimario} ${modo === 'anular' ? '!bg-red-500 hover:!bg-red-400 !text-white' : ''}`}>
            {enviando ? 'Guardando…' : modo === 'anular' ? 'Anular con motivo' : 'Guardar corrección'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
