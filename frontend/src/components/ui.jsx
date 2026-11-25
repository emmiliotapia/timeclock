import React from 'react';
import { X } from 'lucide-react';
import api from '../api';

export const TENANT_ID = '00000000-0000-0000-0000-000000000001';

export function Modal({ title, subtitle, onClose, children, wide = false }) {
  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-[100] p-4" role="dialog" aria-modal="true">
      <div className={`bg-obsidian-900 rounded-2xl shadow-2xl border border-obsidian-800 w-full ${wide ? 'max-w-3xl' : 'max-w-md'} max-h-[92vh] overflow-y-auto`}>
        <div className="flex items-start justify-between p-6 pb-4 border-b border-obsidian-800 sticky top-0 bg-obsidian-900 z-10">
          <div>
            <h3 className="text-lg font-bold text-obsidian-50">{title}</h3>
            {subtitle && <p className="text-gold-500 text-sm font-semibold mt-0.5">{subtitle}</p>}
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg text-obsidian-400 hover:bg-obsidian-800 hover:text-obsidian-100" aria-label="Cerrar">
            <X size={18} />
          </button>
        </div>
        <div className="p-6">{children}</div>
      </div>
    </div>
  );
}

const TONOS = {
  verde: 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/25',
  ambar: 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/25',
  rojo: 'bg-red-500/10 text-red-600 dark:text-red-400 border-red-500/25',
  gris: 'bg-obsidian-950 text-obsidian-300 border-obsidian-700',
  oro: 'bg-gold-500/15 text-gold-600 dark:text-gold-400 border-gold-500/30',
  azul: 'bg-sky-500/10 text-sky-600 dark:text-sky-400 border-sky-500/25',
};

export function Badge({ tono = 'gris', children, title }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border whitespace-nowrap ${TONOS[tono]}`}>
      {children}
    </span>
  );
}

export const inputCls = 'w-full px-4 py-2.5 bg-obsidian-950 border border-obsidian-700 rounded-xl text-obsidian-50 text-sm outline-none focus:ring-2 focus:ring-gold-500';
export const labelCls = 'block text-xs font-semibold text-obsidian-400 mb-1.5 uppercase tracking-wider';
export const btnPrimario = 'px-4 py-2.5 bg-gold-500 text-white dark:text-obsidian-950 rounded-xl font-bold text-sm hover:bg-gold-400 transition-colors shadow-md shadow-gold-500/20 disabled:opacity-50 disabled:cursor-not-allowed';
export const btnSecundario = 'px-4 py-2.5 border border-obsidian-700 text-obsidian-300 rounded-xl font-semibold text-sm hover:bg-obsidian-800 transition-colors disabled:opacity-50';
export const tarjeta = 'bg-obsidian-900 border border-obsidian-800 rounded-2xl shadow-sm';

export const TIPOS = { '0': 'Entrada', '1': 'Salida', '2': 'Salida a comer', '3': 'Regreso de comer' };

export function errorDe(e, porDefecto = 'Ocurrió un error') {
  const d = e?.response?.data?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg.replace('String should have at least 10 characters', 'El motivo debe tener al menos 10 caracteres');
  return porDefecto;
}

/** Descarga un archivo del API respetando el nombre que manda el servidor. */
export async function descargar(url, params, nombrePorDefecto) {
  const res = await api.get(url, { params, responseType: 'blob' });
  const cd = res.headers['content-disposition'] || '';
  const m = cd.match(/filename="([^"]+)"/);
  const nombre = m ? m[1] : nombrePorDefecto;
  const href = URL.createObjectURL(res.data);
  const a = document.createElement('a');
  a.href = href;
  a.download = nombre;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 2000);
  return { nombre, sha256: res.headers['x-archivo-sha256'] };
}

export const fmtFechaHora = (v) => (v ? new Date(v).toLocaleString('es-MX', { dateStyle: 'short', timeStyle: 'short' }) : '—');
export const hhmm = (h) => {
  const m = Math.round((h || 0) * 60);
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
};
