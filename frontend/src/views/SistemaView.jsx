import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock3, Fingerprint, Pencil, Plug, RefreshCw, Router, ShieldCheck, Timer, Wifi, WifiOff } from 'lucide-react';
import api from '../api';
import { Badge, Modal, btnPrimario, btnSecundario, errorDe, fmtFechaHora, inputCls, labelCls, tarjeta } from '../components/ui';

const ESTADO = {
  en_linea: { tono: 'verde', txt: 'En línea', icon: Wifi },
  sin_conexion: { tono: 'rojo', txt: 'Sin conexión', icon: WifiOff },
  pendiente: { tono: 'ambar', txt: 'Sin autorizar', icon: AlertTriangle },
  baja: { tono: 'gris', txt: 'De baja', icon: WifiOff },
};
const TIPO = { adms: 'ADMS (empuja)', bridge: 'Bridge local', kiosco: 'Kiosco web' };
const NTP = {
  ok: { tono: 'verde', txt: 'Sincronizada' },
  desfasado: { tono: 'rojo', txt: 'Desfasada' },
  sin_respuesta: { tono: 'ambar', txt: 'Sin referencia NTP' },
};

function hace(iso) {
  if (!iso) return 'nunca';
  const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return 'hace segundos';
  if (s < 3600) return `hace ${Math.round(s / 60)} min`;
  if (s < 86400) return `hace ${Math.round(s / 3600)} h`;
  return `hace ${Math.round(s / 86400)} d`;
}

function Desfase({ seg, umbral }) {
  if (seg == null) return <span className="text-obsidian-500">sin datos</span>;
  const malo = Math.abs(seg) >= umbral;
  const txt = seg === 0 ? 'exacto' : `${Math.abs(seg)} s ${seg > 0 ? 'atrasado' : 'adelantado'}`;
  return <span className={`font-mono tabular-nums ${malo ? 'text-amber-500 font-bold' : 'text-obsidian-200'}`}>{txt}</span>;
}

/** Reloj grande con la hora del servidor (no la de esta computadora). */
function HoraServidor({ iso }) {
  const [ahora, setAhora] = useState(null);
  useEffect(() => {
    if (!iso) return undefined;
    const base = new Date(iso).getTime();
    const local = Date.now();
    const tick = () => setAhora(new Date(base + (Date.now() - local)));
    tick();
    const t = setInterval(tick, 1000);
    return () => clearInterval(t);
  }, [iso]);
  return (
    <p className="font-mono tabular-nums text-4xl md:text-5xl font-bold text-obsidian-50 tracking-tight">
      {ahora ? ahora.toLocaleTimeString('es-MX', { hour12: false }) : '--:--:--'}
    </p>
  );
}

/** Franja de las revisiones NTP de las últimas 24 h: cada barra es una revisión. */
function FranjaNTP({ historial, umbral }) {
  if (!historial?.length) return null;
  const max = Math.max(umbral * 2, ...historial.map((h) => Math.abs(h.offset_ms || 0)));
  return (
    <div>
      <div className="flex items-end gap-px h-10" aria-label="Desfase del servidor contra NTP en las últimas 24 horas">
        {historial.map((h, i) => {
          const alto = h.estado === 'sin_respuesta' ? 100 : Math.max(8, (Math.abs(h.offset_ms || 0) / max) * 100);
          const color = h.estado === 'ok' ? 'bg-emerald-500/70' : h.estado === 'desfasado' ? 'bg-red-500' : 'bg-amber-500/60';
          return <div key={i} className={`flex-1 min-w-[2px] rounded-sm ${color}`} style={{ height: `${alto}%` }}
            title={`${fmtFechaHora(h.fecha)} · ${h.estado === 'sin_respuesta' ? 'sin respuesta' : `${h.offset_ms} ms`}`} />;
        })}
      </div>
      <div className="flex justify-between text-[10px] text-obsidian-500 mt-1"><span>hace 24 h</span><span>ahora</span></div>
    </div>
  );
}

/** Servidor NTP del cliente: probar y guardar sin editar el .env, y el comando para que el servidor tome esa hora. */
function ConfigNTP({ ntp, modoDemo, onGuardado }) {
  const [texto, setTexto] = useState(ntp.servidores.join(', '));
  const [resultados, setResultados] = useState(null);
  const [ocupado, setOcupado] = useState('');
  const [mensaje, setMensaje] = useState('');
  const lista = texto.split(/[,\s]+/).filter(Boolean).join(' ');

  const llamar = async (tipo) => {
    setOcupado(tipo);
    setMensaje('');
    try {
      const r = tipo === 'probar'
        ? await api.post('/sistema/ntp/probar', { servidores: texto })
        : await api.put('/sistema/ntp', { servidores: texto });
      setResultados(r.data.resultados);
      if (tipo === 'guardar') {
        setMensaje(r.data.mensaje);
        await onGuardado();
      }
    } catch (err) {
      setMensaje(errorDe(err, 'No se pudo completar'));
    } finally {
      setOcupado('');
    }
  };

  return (
    <div className={`${tarjeta} p-6`}>
      <h2 className="text-base font-bold text-obsidian-50 flex items-center gap-2"><Router size={17} className="text-gold-500" /> Servidor de hora (NTP)</h2>
      <p className="text-xs text-obsidian-400 mt-0.5">
        Pon el NTP del cliente (su controlador de dominio o su router). La hora del servidor se compara contra él cada {ntp.intervalo_min} min.
        {ntp.desde_pantalla ? ' Configurado desde esta pantalla.' : ' Ahora se usa el valor de la instalación (.env).'}
      </p>
      <div className="mt-4 flex flex-col md:flex-row gap-3">
        <div className="flex-1">
          <label className={labelCls} htmlFor="ntp-servidores">Servidores (IP o nombre, hasta 3, separados por coma)</label>
          <input id="ntp-servidores" className={`${inputCls} font-mono`} value={texto} placeholder="192.168.1.10"
            onChange={(e) => { setTexto(e.target.value); setResultados(null); }} />
        </div>
        <div className="flex gap-2 md:self-end">
          <button type="button" onClick={() => llamar('probar')} disabled={!!ocupado || !lista} className={`${btnSecundario} inline-flex items-center gap-2`}>
            <Plug size={15} /> {ocupado === 'probar' ? 'Probando…' : 'Probar'}
          </button>
          <button type="button" onClick={() => llamar('guardar')} disabled={!!ocupado || !lista || modoDemo} className={btnPrimario}
            title={modoDemo ? 'En el demo se puede probar, pero no guardar' : undefined}>
            {ocupado === 'guardar' ? 'Guardando…' : 'Guardar'}
          </button>
        </div>
      </div>
      {resultados && (
        <ul className="mt-3 space-y-1.5 text-sm" aria-live="polite">
          {resultados.map((r) => (
            <li key={r.servidor} className="flex items-center gap-2">
              {r.responde ? <CheckCircle2 size={15} className="text-emerald-500 shrink-0" /> : <AlertTriangle size={15} className="text-red-500 shrink-0" />}
              <span className="font-mono text-obsidian-100">{r.servidor}</span>
              <span className="text-obsidian-400">
                {r.responde ? `responde · desfase ${r.offset_ms > 0 ? '+' : ''}${r.offset_ms} ms · respuesta ${r.rtt_ms} ms` : `no responde (${r.error})`}
              </span>
            </li>
          ))}
        </ul>
      )}
      {mensaje && <p className="mt-3 text-sm text-obsidian-100" role="status">{mensaje}</p>}
      {lista && (
        <div className="mt-4 p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-800 text-xs text-obsidian-300 space-y-1.5">
          <p>Para que el <b className="text-obsidian-100">servidor</b> tome su hora de este NTP (esta pantalla solo la revisa), corre en la carpeta de instalación:</p>
          <p>Linux: <code className="font-mono text-obsidian-100 select-all">sudo ./instalacion/configurar_ntp.sh {lista}</code></p>
          <p>Windows (PowerShell como administrador): <code className="font-mono text-obsidian-100 select-all">.\instalacion\configurar_ntp.ps1 {lista}</code></p>
        </div>
      )}
    </div>
  );
}

function EditarModal({ disp, onClose, onDone }) {
  const [form, setForm] = useState({ nombre: disp.nombre || '', sucursal: disp.sucursal || '' });
  const [error, setError] = useState('');
  const guardar = async (e) => {
    e.preventDefault();
    try {
      await api.put(`/dispositivos/${disp.id}`, form);
      onDone();
      onClose();
    } catch (err) {
      setError(errorDe(err, 'No se pudo guardar'));
    }
  };
  return (
    <Modal title="Datos del reloj" subtitle={`SN ${disp.sn}`} onClose={onClose}>
      <form onSubmit={guardar} className="space-y-4">
        <div>
          <label className={labelCls}>Dónde está</label>
          <input className={inputCls} placeholder="Ej.: Lobby de recepción" value={form.nombre} onChange={(e) => setForm({ ...form, nombre: e.target.value })} />
        </div>
        <div>
          <label className={labelCls}>Centro de trabajo</label>
          <input className={inputCls} placeholder="Ej.: Sucursal Centro" value={form.sucursal} onChange={(e) => setForm({ ...form, sucursal: e.target.value })} />
        </div>
        {error && <p className="text-sm text-red-500" role="alert">{error}</p>}
        <div className="flex gap-3">
          <button type="button" onClick={onClose} className={`flex-1 ${btnSecundario}`}>Cancelar</button>
          <button type="submit" className={`flex-1 ${btnPrimario}`}>Guardar</button>
        </div>
      </form>
    </Modal>
  );
}

export default function SistemaView({ user }) {
  const [datos, setDatos] = useState(null);
  const [revisando, setRevisando] = useState(false);
  const [aviso, setAviso] = useState('');
  const [editar, setEditar] = useState(null);
  const esAdmin = ['ROOT', 'ADMIN'].includes(user.rol);

  const cargar = useCallback(async () => {
    const r = await api.get('/sistema/estado');
    setDatos(r.data);
  }, []);

  useEffect(() => {
    cargar();
    const t = setInterval(cargar, 30000);
    return () => clearInterval(t);
  }, [cargar]);

  const accion = async (fn, ok) => {
    setAviso('');
    try {
      const r = await fn();
      setAviso(r?.data?.mensaje || ok);
      await cargar();
    } catch (err) {
      setAviso(errorDe(err, 'No se pudo completar'));
    }
  };

  const revisarAhora = async () => {
    setRevisando(true);
    try {
      await api.post('/sistema/revisar-hora');
      await cargar();
    } finally {
      setRevisando(false);
    }
  };

  if (!datos) return <div className="text-obsidian-400 text-sm">Cargando estado de relojes…</div>;
  const { ntp } = datos;
  const ult = ntp.ultima;
  const umbralReloj = datos.config.umbral_reloj_seg;
  const fisicos = datos.dispositivos.filter((d) => d.tipo !== 'kiosco');
  const enLinea = fisicos.filter((d) => d.estado === 'en_linea').length;

  return (
    <div className="space-y-6">
      <div className="grid lg:grid-cols-5 gap-5">
        <div className={`${tarjeta} p-6 lg:col-span-3`}>
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-obsidian-400 flex items-center gap-1.5"><Clock3 size={13} /> Hora oficial del servidor</p>
              <div className="mt-2"><HoraServidor iso={datos.hora_servidor} /></div>
              <p className="text-sm text-obsidian-400 mt-1">{datos.zona} · UTC{datos.utc_offset}</p>
            </div>
            <button onClick={revisarAhora} disabled={revisando} className={`${btnSecundario} inline-flex items-center gap-2 shrink-0`}>
              <RefreshCw size={15} className={revisando ? 'animate-spin' : ''} /> Revisar ahora
            </button>
          </div>
          <div className="mt-5 grid sm:grid-cols-3 gap-3">
            <div className="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-800">
              <p className="text-[11px] text-obsidian-400 uppercase tracking-wider font-semibold">Contra NTP</p>
              <div className="mt-1.5">{ult ? <Badge tono={NTP[ult.estado]?.tono}>{NTP[ult.estado]?.txt}</Badge> : <Badge tono="gris">Sin revisar</Badge>}</div>
            </div>
            <div className="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-800">
              <p className="text-[11px] text-obsidian-400 uppercase tracking-wider font-semibold">Diferencia</p>
              <p className="font-mono tabular-nums text-lg font-bold text-obsidian-50 mt-0.5">
                {ult?.offset_ms != null ? `${ult.offset_ms > 0 ? '+' : ''}${ult.offset_ms} ms` : '—'}
              </p>
              <p className="text-[10px] text-obsidian-500">tolerancia ±{ntp.umbral_ms} ms</p>
            </div>
            <div className="p-3.5 rounded-xl bg-obsidian-950 border border-obsidian-800 min-w-0">
              <p className="text-[11px] text-obsidian-400 uppercase tracking-wider font-semibold">Referencia</p>
              <p className="text-sm text-obsidian-100 mt-1 truncate" title={ult?.servidor}>{ult?.servidor || ntp.servidores.join(', ')}</p>
              <p className="text-[10px] text-obsidian-500">{ult ? `revisada ${hace(ult.fecha)}` : `cada ${ntp.intervalo_min} min`}</p>
            </div>
          </div>
          <div className="mt-5">
            <p className="text-xs text-obsidian-400 mb-2">
              Últimas 24 h: {ntp.ok_24h} de {ntp.revisiones_24h} revisiones dentro de tolerancia. Cada revisión queda en una bitácora que no se puede borrar.
            </p>
            <FranjaNTP historial={ntp.historial} umbral={ntp.umbral_ms} />
          </div>
        </div>

        <div className={`${tarjeta} p-6 lg:col-span-2 flex flex-col`}>
          <p className="text-xs font-semibold uppercase tracking-wider text-obsidian-400 flex items-center gap-1.5"><ShieldCheck size={13} /> Qué revisar</p>
          {datos.alertas.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center text-center py-6">
              <CheckCircle2 size={36} className="text-emerald-500" />
              <p className="font-bold text-obsidian-50 mt-2">Todo en orden</p>
              <p className="text-sm text-obsidian-400">Hora sincronizada y {enLinea} de {fisicos.length} relojes en línea.</p>
            </div>
          ) : (
            <ul className="mt-3 space-y-2.5">
              {datos.alertas.map((a, i) => (
                <li key={i} className={`flex gap-2.5 text-sm p-3 rounded-xl border ${a.nivel === 'rojo' ? 'border-red-500/30 bg-red-500/5' : 'border-amber-500/30 bg-amber-500/5'}`}>
                  <AlertTriangle size={16} className={`shrink-0 mt-0.5 ${a.nivel === 'rojo' ? 'text-red-500' : 'text-amber-500'}`} />
                  <span className="text-obsidian-100">{a.texto}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {esAdmin && <ConfigNTP ntp={ntp} modoDemo={datos.modo_demo} onGuardado={cargar} />}

      <div className={`${tarjeta} overflow-hidden`}>
        <div className="p-5 border-b border-obsidian-800 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-obsidian-50 flex items-center gap-2"><Fingerprint size={17} className="text-gold-500" /> Relojes checadores</h2>
            <p className="text-xs text-obsidian-400 mt-0.5">
              Un reloj nuevo aparece solo al conectarse. {datos.config.acepta_nuevos ? 'En esta instalación se autoriza automáticamente.' : 'Queda sin autorizar y conserva sus checadas hasta que lo autorices.'}
              {datos.config.ajuste_automatico && ` Si uno se desvía ${umbralReloj} s o más, el servidor le corrige la hora.`}
            </p>
          </div>
          <span className="text-sm text-obsidian-300 shrink-0"><b className="text-obsidian-50">{enLinea}</b> de {fisicos.length} en línea</span>
        </div>
        {aviso && <p className="px-5 py-2.5 text-sm bg-gold-500/10 text-obsidian-100 border-b border-obsidian-800" role="status">{aviso}</p>}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-obsidian-950/60 text-obsidian-400 text-xs font-semibold border-b border-obsidian-800">
              <tr>
                <th className="px-5 py-3">Reloj</th>
                <th className="px-5 py-3">Estado</th>
                <th className="px-5 py-3">Último contacto</th>
                <th className="px-5 py-3">Última checada</th>
                <th className="px-5 py-3">Hora del reloj</th>
                <th className="px-5 py-3 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-800/70">
              {datos.dispositivos.map((d) => {
                const E = ESTADO[d.estado] || ESTADO.baja;
                return (
                  <tr key={d.id} className="align-top hover:bg-obsidian-950/50">
                    <td className="px-5 py-3.5">
                      <p className="font-semibold text-obsidian-50">{d.nombre || <span className="text-obsidian-400 italic">Sin nombre</span>}</p>
                      <p className="text-xs text-obsidian-400 font-mono">{d.sn}</p>
                      <p className="text-[11px] text-obsidian-500 mt-0.5">{TIPO[d.tipo] || d.tipo}{d.sucursal ? ` · ${d.sucursal}` : ''}{d.ip ? ` · ${d.ip}` : ''}</p>
                    </td>
                    <td className="px-5 py-3.5"><Badge tono={E.tono}><E.icon size={11} className="inline mr-1 -mt-px" />{E.txt}</Badge></td>
                    <td className="px-5 py-3.5 text-xs text-obsidian-300" title={fmtFechaHora(d.ultima_conexion)}>{d.tipo === 'kiosco' ? '—' : hace(d.ultima_conexion)}</td>
                    <td className="px-5 py-3.5 text-xs text-obsidian-300" title={fmtFechaHora(d.ultima_checada)}>{hace(d.ultima_checada)}</td>
                    <td className="px-5 py-3.5 text-xs">
                      {d.tipo === 'kiosco' ? <span className="text-obsidian-400">usa la del servidor</span> : <Desfase seg={d.desfase_seg} umbral={umbralReloj} />}
                      {d.ajuste_en_espera && <p className="text-[11px] text-sky-500 mt-0.5 flex items-center gap-1"><Timer size={11} /> ajuste enviado</p>}
                      {!d.ajuste_en_espera && d.ultimo_ajuste_hora && <p className="text-[11px] text-obsidian-500 mt-0.5">ajustada {hace(d.ultimo_ajuste_hora)}</p>}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex justify-end gap-1.5 flex-wrap">
                        {esAdmin && d.estado === 'pendiente' && (
                          <button onClick={() => accion(() => api.put(`/dispositivos/${d.id}`, { autorizado: true }), `Reloj ${d.sn} autorizado: enviará sus checadas en su siguiente conexión.`)}
                            className="px-3 py-1.5 rounded-lg bg-gold-500 text-obsidian-950 text-xs font-bold">Autorizar</button>
                        )}
                        {d.tipo !== 'kiosco' && d.autorizado && d.activo && (
                          <button onClick={() => accion(() => api.post(`/dispositivos/${d.id}/ajustar-hora`))} title="Poner en el reloj la hora del servidor"
                            className="px-3 py-1.5 rounded-lg border border-obsidian-700 text-obsidian-200 text-xs font-semibold hover:border-gold-500 inline-flex items-center gap-1"><Clock3 size={12} /> Ajustar hora</button>
                        )}
                        {esAdmin && (
                          <button onClick={() => setEditar(d)} aria-label={`Editar ${d.sn}`} className="p-1.5 rounded-lg border border-obsidian-700 text-obsidian-300 hover:border-gold-500"><Pencil size={13} /></button>
                        )}
                        {esAdmin && d.tipo !== 'kiosco' && d.autorizado && (
                          <button onClick={() => accion(() => api.put(`/dispositivos/${d.id}`, { activo: !d.activo }), d.activo ? `${d.sn} dado de baja: ya no se aceptan sus checadas.` : `${d.sn} reactivado.`)}
                            className="px-3 py-1.5 rounded-lg text-xs font-semibold text-obsidian-400 hover:text-red-500">{d.activo ? 'Dar de baja' : 'Reactivar'}</button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className={`${tarjeta} p-6`}>
        <h2 className="text-base font-bold text-obsidian-50 flex items-center gap-2"><Plug size={17} className="text-gold-500" /> Conectar un reloj</h2>
        <div className="mt-4 grid md:grid-cols-2 gap-5 text-sm text-obsidian-300">
          <div>
            <p className="font-semibold text-obsidian-100 flex items-center gap-1.5"><Router size={14} /> Relojes con ADMS (envían solos)</p>
            <ol className="list-decimal ml-5 mt-2 space-y-1">
              <li>En el reloj: Comunicación → Servidor en la nube (ADMS).</li>
              <li>Dirección: <span className="font-mono text-obsidian-100">{window.location.hostname}</span>, puerto <span className="font-mono text-obsidian-100">{window.location.port || (window.location.protocol === 'https:' ? '443' : '80')}</span>.</li>
              <li>El reloj aparece aquí en menos de un minuto. Autorízalo y ponle nombre.</li>
            </ol>
          </div>
          <div>
            <p className="font-semibold text-obsidian-100 flex items-center gap-1.5"><Plug size={14} /> Relojes sin ADMS (bridge local)</p>
            <p className="mt-2">El bridge lee el reloj por la red local (puerto 4370) cada minuto, manda las checadas y su hora, y corrige la hora del reloj cuando el servidor lo pide. Si no hay conexión, las checadas se quedan en el reloj y se mandan después.</p>
          </div>
        </div>
      </div>

      {editar && <EditarModal disp={editar} onClose={() => setEditar(null)} onDone={cargar} />}
    </div>
  );
}
