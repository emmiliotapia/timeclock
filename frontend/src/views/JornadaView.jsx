import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { format, subDays, startOfWeek, addDays } from 'date-fns';
import { Scale, AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, Sun, Moon, Sunrise } from 'lucide-react';
import api from '../api';
import { Badge, TENANT_ID, inputCls, labelCls, tarjeta, hhmm } from '../components/ui';

const ICONO_JORNADA = { diurna: Sun, nocturna: Moon, mixta: Sunrise };

function rangoInicial() {
  const lunes = startOfWeek(subDays(new Date(), 7), { weekStartsOn: 1 });
  return { inicio: format(subDays(lunes, 7), 'yyyy-MM-dd'), fin: format(addDays(lunes, 6), 'yyyy-MM-dd') };
}

function Kpi({ label, valor, nota, tono = 'text-obsidian-50' }) {
  return (
    <div className={`${tarjeta} p-5`}>
      <p className="text-obsidian-400 text-[11px] font-semibold uppercase tracking-wider">{label}</p>
      <p className={`font-mono tabular-nums text-2xl font-bold mt-2 ${tono}`}>{valor}</p>
      {nota && <p className="text-[11px] text-obsidian-500 mt-1">{nota}</p>}
    </div>
  );
}

export default function JornadaView() {
  const [rango, setRango] = useState(rangoInicial);
  const [areas, setAreas] = useState([]);
  const [sucursales, setSucursales] = useState([]);
  const [area, setArea] = useState('');
  const [sucursal, setSucursal] = useState('');
  const [reglas, setReglas] = useState([]);
  const [datos, setDatos] = useState({ dias: [], semanas: [] });
  const [cargando, setCargando] = useState(true);
  const [abierto, setAbierto] = useState(null);
  const [soloAlertas, setSoloAlertas] = useState(false);

  useEffect(() => {
    Promise.all([
      api.get('/areas', { params: { tenant_id: TENANT_ID } }),
      api.get('/sucursales', { params: { tenant_id: TENANT_ID } }),
      api.get('/jornada/reglas'),
    ]).then(([a, s, r]) => { setAreas(a.data); setSucursales(s.data); setReglas(r.data); });
  }, []);

  const cargar = useCallback(async () => {
    setCargando(true);
    try {
      const params = { tenant_id: TENANT_ID, fecha_inicio: rango.inicio, fecha_fin: rango.fin };
      if (area) params.area_id = area;
      if (sucursal) params.sucursal = sucursal;
      const res = await api.get('/jornada/semanal', { params });
      setDatos(res.data);
    } finally {
      setCargando(false);
    }
  }, [rango, area, sucursal]);

  useEffect(() => { cargar(); }, [cargar]);

  const anioActual = new Date().getFullYear();
  const reglaActual = reglas.find((r) => r.anio === anioActual) || reglas[0];

  const kpis = useMemo(() => {
    const s = datos.semanas;
    return {
      semanas: s.length,
      incumplen: s.filter((x) => !x.cumple).length,
      dobles: s.reduce((a, x) => a + x.extra_dobles, 0),
      triples: s.reduce((a, x) => a + x.extra_triples, 0),
      domingos: s.reduce((a, x) => a + x.domingos_trabajados, 0),
    };
  }, [datos]);

  const semanas = useMemo(
    () => (soloAlertas ? datos.semanas.filter((s) => s.alertas.length) : datos.semanas),
    [datos, soloAlertas]
  );

  const diasDe = (s) => datos.dias.filter((d) => d.empleado_id === s.empleado_id && d.fecha >= s.semana_inicio && d.fecha <= s.semana_fin);

  return (
    <div className="space-y-6">
      <div className={`${tarjeta} p-6`}>
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div>
            <h1 className="text-2xl font-extrabold text-obsidian-50 tracking-tight flex items-center gap-2.5">
              <Scale className="text-gold-500" size={24} /> Jornada laboral y reforma 40 horas
            </h1>
            <p className="text-obsidian-400 text-sm mt-1 max-w-2xl">
              Horas ordinarias, tiempo extra doble y triple, domingos y descansos calculados con las reglas del año.
              Los números legales salen de configuración (<code className="text-xs">reglas_jornada.json</code>), no del código.
            </p>
          </div>
          {reglaActual && (
            <div className="flex items-end gap-1.5" aria-label="Tope semanal por año">
              {reglas.map((r) => (
                <div key={r.anio} className="flex flex-col items-center gap-1">
                  <span className={`font-mono text-[11px] ${r.anio === anioActual ? 'text-gold-500 font-bold' : 'text-obsidian-400'}`}>{r.tope_semanal} h</span>
                  <div className={`w-9 rounded-t-md ${r.anio === anioActual ? 'bg-gold-500' : 'bg-obsidian-700'}`} style={{ height: `${(r.tope_semanal - 34) * 4}px` }} />
                  <span className={`text-[11px] ${r.anio === anioActual ? 'text-obsidian-50 font-semibold' : 'text-obsidian-500'}`}>{r.anio}{r.anio === 2030 ? '+' : ''}</span>
                </div>
              ))}
            </div>
          )}
        </div>
        {reglaActual && (
          <div className="mt-5 grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-obsidian-950 border border-obsidian-800"><span className="text-obsidian-400">Límite diario</span><p className="font-semibold text-obsidian-100 mt-0.5">Diurna {reglaActual.limites_diarios.diurna} h · Nocturna {reglaActual.limites_diarios.nocturna} h · Mixta {reglaActual.limites_diarios.mixta} h</p></div>
            <div className="p-3 rounded-xl bg-obsidian-950 border border-obsidian-800"><span className="text-obsidian-400">Extra permitida (pago doble)</span><p className="font-semibold text-obsidian-100 mt-0.5">{reglaActual.extra_max_semanal} h/sem · {reglaActual.extra_max_diaria} h/día · {reglaActual.extra_max_dias} días</p></div>
            <div className="p-3 rounded-xl bg-obsidian-950 border border-obsidian-800"><span className="text-obsidian-400">Máximo por día</span><p className="font-semibold text-obsidian-100 mt-0.5">{reglaActual.tope_diario_total} h ordinaria + extra</p></div>
            <div className="p-3 rounded-xl bg-obsidian-950 border border-obsidian-800"><span className="text-obsidian-400">Descanso y domingo</span><p className="font-semibold text-obsidian-100 mt-0.5">1 por cada {reglaActual.max_dias_consecutivos} días · prima {reglaActual.prima_dominical * 100}%</p></div>
          </div>
        )}
      </div>

      <div className={`${tarjeta} p-5 grid grid-cols-1 md:grid-cols-5 gap-4 items-end`}>
        <div><label className={labelCls}>Desde</label><input type="date" className={inputCls} value={rango.inicio} onChange={(e) => setRango({ ...rango, inicio: e.target.value })} /></div>
        <div><label className={labelCls}>Hasta</label><input type="date" className={inputCls} value={rango.fin} onChange={(e) => setRango({ ...rango, fin: e.target.value })} /></div>
        <div>
          <label className={labelCls}>Área</label>
          <select className={inputCls} value={area} onChange={(e) => setArea(e.target.value)}>
            <option value="">Todas</option>
            {areas.map((a) => <option key={a.id} value={a.id}>{a.nombre_area}</option>)}
          </select>
        </div>
        <div>
          <label className={labelCls}>Centro de trabajo</label>
          <select className={inputCls} value={sucursal} onChange={(e) => setSucursal(e.target.value)}>
            <option value="">Todos</option>
            {sucursales.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
        <label className="flex items-center gap-2 text-sm text-obsidian-200 pb-2.5 cursor-pointer select-none">
          <input type="checkbox" className="accent-amber-500 w-4 h-4" checked={soloAlertas} onChange={(e) => setSoloAlertas(e.target.checked)} />
          Solo semanas con alertas
        </label>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <Kpi label="Semanas evaluadas" valor={kpis.semanas} />
        <Kpi label="Fuera de límites" valor={kpis.incumplen} tono={kpis.incumplen ? 'text-red-500' : 'text-emerald-500'} nota="Extra triple, >12 h o sin descanso" />
        <Kpi label="Extra dobles" valor={hhmm(kpis.dobles)} tono="text-amber-500" nota="Pago +100 %" />
        <Kpi label="Extra triples" valor={hhmm(kpis.triples)} tono={kpis.triples ? 'text-red-500' : 'text-obsidian-50'} nota="Exceden el límite permitido" />
        <Kpi label="Domingos trabajados" valor={kpis.domingos} tono="text-gold-500" nota="Prima dominical" />
      </div>

      <div className={`${tarjeta} overflow-hidden`}>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-obsidian-950/60 text-obsidian-400 text-xs font-semibold border-b border-obsidian-800">
              <tr>
                <th className="px-4 py-3 w-8" />
                <th className="px-4 py-3">Trabajador</th>
                <th className="px-4 py-3">Semana</th>
                <th className="px-4 py-3 text-right">Tope</th>
                <th className="px-4 py-3 text-right">Días</th>
                <th className="px-4 py-3 text-right">Trabajadas</th>
                <th className="px-4 py-3 text-right">Ordinarias</th>
                <th className="px-4 py-3 text-right">Dobles</th>
                <th className="px-4 py-3 text-right">Triples</th>
                <th className="px-4 py-3">Estado</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-800/70">
              {cargando ? (
                <tr><td colSpan={10} className="px-6 py-12 text-center text-obsidian-400">Calculando jornadas…</td></tr>
              ) : semanas.length === 0 ? (
                <tr><td colSpan={10} className="px-6 py-12 text-center text-obsidian-400">Sin semanas en este rango.</td></tr>
              ) : semanas.map((s) => {
                const key = `${s.empleado_id}-${s.semana_inicio}`;
                const open = abierto === key;
                return (
                  <React.Fragment key={key}>
                    <tr className="hover:bg-obsidian-950/50 cursor-pointer" onClick={() => setAbierto(open ? null : key)}>
                      <td className="px-4 py-3 text-obsidian-400">{open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}</td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-obsidian-50">{s.empleado}</p>
                        <p className="text-xs text-obsidian-400">#{s.id_reloj} · {s.area}</p>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-obsidian-300 whitespace-nowrap">{s.semana_inicio.slice(5)} → {s.semana_fin.slice(5)}</td>
                      <td className="px-4 py-3 text-right font-mono text-obsidian-300">{s.tope_semanal} h</td>
                      <td className="px-4 py-3 text-right font-mono">{s.dias_trabajados}</td>
                      <td className="px-4 py-3 text-right font-mono text-obsidian-50">{hhmm(s.horas_trabajadas)}</td>
                      <td className="px-4 py-3 text-right font-mono">{hhmm(s.ordinarias)}</td>
                      <td className="px-4 py-3 text-right font-mono text-amber-500">{s.extra_dobles ? hhmm(s.extra_dobles) : '—'}</td>
                      <td className="px-4 py-3 text-right font-mono text-red-500">{s.extra_triples ? hhmm(s.extra_triples) : '—'}</td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          {s.cumple ? <Badge tono="verde"><CheckCircle2 size={11} /> En límites</Badge> : <Badge tono="rojo"><AlertTriangle size={11} /> {s.incumplimientos} incumplimiento(s)</Badge>}
                          {s.domingos_trabajados > 0 && <Badge tono="oro">{s.domingos_trabajados} domingo(s)</Badge>}
                          {s.alertas.length > s.incumplimientos && <Badge tono="ambar">{s.alertas.length - s.incumplimientos} aviso(s)</Badge>}
                        </div>
                      </td>
                    </tr>
                    {open && (
                      <tr className="bg-obsidian-950/40">
                        <td colSpan={10} className="px-6 py-4">
                          <table className="w-full text-xs">
                            <thead className="text-obsidian-500">
                              <tr>
                                <th className="text-left py-1.5">Día</th><th className="text-left">Jornada</th><th className="text-left">Pactado</th>
                                <th className="text-left">Real</th><th className="text-right">Trab.</th><th className="text-right">Ord.</th>
                                <th className="text-right">Dobles</th><th className="text-right">Triples</th><th className="text-left pl-4">Alertas y notas</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-obsidian-800/60">
                              {diasDe(s).map((d) => {
                                const Icono = ICONO_JORNADA[d.tipo_jornada] || Sun;
                                return (
                                  <tr key={d.fecha} className="align-top">
                                    <td className="py-2 font-semibold text-obsidian-100 whitespace-nowrap">{d.dia} {d.fecha.slice(8)}{d.domingo && <span className="text-gold-500"> ★</span>}</td>
                                    <td className="py-2 capitalize text-obsidian-300 whitespace-nowrap"><Icono size={12} className="inline mr-1" />{d.tipo_jornada}</td>
                                    <td className="py-2 font-mono text-obsidian-400">{d.entrada_pactada}–{d.salida_pactada}</td>
                                    <td className="py-2 font-mono text-obsidian-100 whitespace-nowrap">{d.entrada}{d.salida_comida && ` · ${d.salida_comida}/${d.regreso_comida || '?'}`} – {d.salida || '?'}{d.retardo_min > 0 && <span className="text-amber-500"> (+{d.retardo_min} min)</span>}</td>
                                    <td className="py-2 text-right font-mono">{hhmm(d.horas_trabajadas)}</td>
                                    <td className="py-2 text-right font-mono">{hhmm(d.ordinarias)}</td>
                                    <td className="py-2 text-right font-mono text-amber-500">{d.extra_dobles ? hhmm(d.extra_dobles) : ''}</td>
                                    <td className="py-2 text-right font-mono text-red-500">{d.extra_triples ? hhmm(d.extra_triples) : ''}</td>
                                    <td className="py-2 pl-4 space-y-0.5">
                                      {d.alertas.map((a, i) => <p key={i} className="text-amber-500">⚠ {a}</p>)}
                                      {d.notas.map((n, i) => <p key={`n${i}`} className="text-sky-500">✎ {n}</p>)}
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
