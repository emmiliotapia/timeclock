import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { Routes, Route, Navigate, useNavigate, useLocation } from 'react-router-dom';
import api from './api';
import { format } from 'date-fns';
import { es } from 'date-fns/locale';
import { Activity, Clock, CheckCircle, AlertCircle, Edit, Ban, Search, Building2, ArrowUpDown, PlusCircle,
  ShieldCheck, AlertTriangle, FileSignature, ArrowRight, Users, CalendarClock, Hourglass } from 'lucide-react';
import DashboardLayout from './components/DashboardLayout';
import DirectorioView from './views/DirectorioView';
import ReportesView from './views/ReportesView';
import ConfiguracionView from './views/ConfiguracionView';
import Login from './views/Login';
import AreasView from './views/AreasView';
import HorariosView from './views/HorariosView';
import JornadaView from './views/JornadaView';
import AuditoriaView from './views/AuditoriaView';
import KioscoView from './views/KioscoView';
import SistemaView from './views/SistemaView';
import CorreccionModal from './components/CorreccionModal';
import { Badge } from './components/ui';

const ROLES_CORRIGEN = ['ROOT', 'ADMIN', 'RRHH'];

const MOCK_TENANT_ID = '00000000-0000-0000-0000-000000000001';

// Tarjeta de una de las tres columnas del inicio (Requiere atención / Cumplimiento / En turno)
function TarjetaInicio({ icono: Icono, titulo, conteo, tono = 'gris', children, vacio }) {
  const vacia = React.Children.count(children) === 0;
  return (
    <div className="bg-obsidian-900 border border-obsidian-800 rounded-2xl shadow-sm flex flex-col overflow-hidden">
      <div className="px-5 py-3.5 border-b border-obsidian-800 flex items-center justify-between">
        <h3 className="text-sm font-bold text-obsidian-50 flex items-center gap-2"><Icono size={16} className="text-obsidian-400" /> {titulo}</h3>
        {conteo > 0 && <Badge tono={tono}>{conteo}</Badge>}
      </div>
      {vacia ? (
        <div className="flex-1 flex flex-col items-center justify-center text-center px-5 py-8">
          <CheckCircle size={26} className="text-emerald-500 mb-2" />
          <p className="text-sm text-obsidian-400">{vacio}</p>
        </div>
      ) : <div className="divide-y divide-obsidian-800/70">{children}</div>}
    </div>
  );
}

// Una fila con iniciales/icono, texto y una píldora; opcionalmente lleva a otra vista
function FilaInicio({ inicial, icono: Icono, titulo, detalle, pill, onClick }) {
  return (
    <button type="button" onClick={onClick} disabled={!onClick}
      className={`w-full text-left flex items-center gap-3 px-5 py-3 ${onClick ? 'hover:bg-obsidian-950/60 cursor-pointer' : 'cursor-default'} transition-colors`}>
      <div className="w-9 h-9 rounded-xl bg-obsidian-950 border border-obsidian-800 flex items-center justify-center text-obsidian-400 font-bold text-xs shrink-0">
        {inicial || (Icono && <Icono size={16} />)}
      </div>
      <div className="flex-1 min-w-0">
        <p className="font-semibold text-sm text-obsidian-100 truncate">{titulo}</p>
        <p className="text-xs text-obsidian-400 truncate">{detalle}</p>
      </div>
      {pill}
    </button>
  );
}

function InicioView({ user }) {
  const [recentRecords, setRecentRecords] = useState([]);
  const [stats, setStats] = useState({ asistencias_hoy: 0, retardos_hoy: 0, faltas_hoy: 0, empleados_totales: 0 });
  const [areas, setAreas] = useState([]);
  const [selectedArea, setSelectedArea] = useState('');
  const [loading, setLoading] = useState(true);
  const [sortConfig, setSortConfig] = useState({ key: 'timestamp_checada', direction: 'desc' });
  const [searchTerm, setSearchTerm] = useState('');

  // Correcciones con bitácora (ROOT, ADMIN, RRHH): nunca se edita ni borra la checada original
  const [accion, setAccion] = useState(null); // { modo: 'corregir' | 'anular' | 'alta', registro }
  const [empleadosLista, setEmpleadosLista] = useState([]);
  const puedeCorregir = ROLES_CORRIGEN.includes(user.rol);
  const navigate = useNavigate();
  const [resumen, setResumen] = useState(null); // cumplimiento + jornada (datos más pesados, cada 60 s)

  // Lunes de la semana en curso (para las alertas de jornada)
  const lunes = useMemo(() => {
    const d = new Date(); d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    return d;
  }, []);

  const fetchResumen = useCallback(async () => {
    const hoy = format(new Date(), 'yyyy-MM-dd');
    const [acuerdos, sistema, integridad, jornada] = await Promise.all([
      api.get(`/acuerdos/estado?tenant_id=${MOCK_TENANT_ID}`).catch(() => ({ data: {} })),
      api.get('/sistema/estado').catch(() => ({ data: { alertas: [] } })),
      api.get('/auditoria/verificar', { params: { tenant_id: MOCK_TENANT_ID } }).catch(() => ({ data: {} })),
      api.get('/jornada/semanal', { params: { tenant_id: MOCK_TENANT_ID, fecha_inicio: format(lunes, 'yyyy-MM-dd'), fecha_fin: hoy } }).catch(() => ({ data: { dias: [] } })),
    ]);
    const estados = Object.values(acuerdos.data || {});
    // Una alerta por empleado/semana: la primera que aparezca ese día (12 h, art. 69, sin salida…)
    const porEmpleado = new Map();
    for (const d of (jornada.data.dias || [])) {
      if (d.alertas?.length && !porEmpleado.has(d.empleado_id)) {
        porEmpleado.set(d.empleado_id, { empleado: d.empleado, area: d.area, alerta: d.alertas[0], fecha: d.fecha });
      }
    }
    setResumen({
      acuerdosPendientes: estados.filter((e) => e.estado === 'pendiente').length,
      acuerdosViejos: estados.filter((e) => e.estado === 'desactualizado').length,
      alertasReloj: (sistema.data.alertas || []),
      integra: integridad.data.integra,
      totalChecadas: integridad.data.total || 0,
      diferidasSinRevisar: integridad.data.diferidas || 0,
      jornada: [...porEmpleado.values()],
    });
  }, [lunes]);

  useEffect(() => {
    fetchResumen();
    const t = setInterval(fetchResumen, 60000);
    return () => clearInterval(t);
  }, [fetchResumen]);

  // Quién está en turno ahora: su último evento de hoy no es una salida (tipo '1')
  const enTurno = useMemo(() => {
    const hoy = format(new Date(), 'yyyy-MM-dd');
    const ultimoPorEmp = new Map();
    for (const r of recentRecords) {
      if (r.estado !== 'vigente' || format(new Date(r.timestamp_checada), 'yyyy-MM-dd') !== hoy) continue;
      const prev = ultimoPorEmp.get(r.id_reloj);
      if (!prev || new Date(r.timestamp_checada) > new Date(prev.timestamp_checada)) ultimoPorEmp.set(r.id_reloj, r);
    }
    return [...ultimoPorEmp.values()].filter((r) => r.tipo_registro !== '1')
      .sort((a, b) => new Date(b.timestamp_checada) - new Date(a.timestamp_checada));
  }, [recentRecords]);

  useEffect(() => {
    const fetchAreas = async () => {
      try {
        const res = await api.get(`/areas`, { params: { tenant_id: MOCK_TENANT_ID } });
        setAreas(res.data);
      } catch (error) {
        console.error("Error fetching areas:", error);
      }
    };
    fetchAreas();
  }, []);

  const fetchData = useCallback(async () => {
    try {
      const today = format(new Date(), 'yyyy-MM-dd');
      const params = { tenant_id: MOCK_TENANT_ID };
      if (selectedArea) params.area_id = selectedArea;

      const [recordsRes, statsRes] = await Promise.all([
        api.get(`/registros/recientes`, { params: { ...params, limit: 100 } }),
        api.get(`/dashboard/stats`, { params: { ...params, fecha_hoy: today } })
      ]);
      setRecentRecords(recordsRes.data);
      setStats(statsRes.data);
    } catch (error) {
      console.error("Error fetching dashboard data:", error);
    } finally {
      setLoading(false);
    }
  }, [selectedArea]);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 10000);
    return () => clearInterval(interval);
  }, [fetchData]);

  const handleSort = (key) => {
    let direction = 'asc';
    if (sortConfig.key === key && sortConfig.direction === 'asc') {
      direction = 'desc';
    }
    setSortConfig({ key, direction });
  };

  const sortedRecords = useMemo(() => {
    let filtered = recentRecords;
    if (searchTerm) {
      const lower = searchTerm.toLowerCase();
      filtered = recentRecords.filter(r => 
        r.nombre_empleado.toLowerCase().includes(lower) || 
        (r.id_reloj && r.id_reloj.toString().includes(lower))
      );
    }

    return [...filtered].sort((a, b) => {
      const key = sortConfig.key;
      const direction = sortConfig.direction === 'asc' ? 1 : -1;

      if (key === 'timestamp_checada') {
        const valA = new Date(a[key]).getTime();
        const valB = new Date(b[key]).getTime();
        return (valA - valB) * direction;
      }

      const valA = a[key]?.toString().toLowerCase() || '';
      const valB = b[key]?.toString().toLowerCase() || '';
      
      if (valA < valB) return -1 * direction;
      if (valA > valB) return 1 * direction;
      return 0;
    });
  }, [recentRecords, sortConfig, searchTerm]);

  const abrirAlta = async () => {
    if (!empleadosLista.length) {
      const res = await api.get('/empleados', { params: { tenant_id: MOCK_TENANT_ID } });
      setEmpleadosLista(res.data);
    }
    setAccion({ modo: 'alta', registro: null });
  };

  const todayStr = format(new Date(), "EEEE, d 'de' MMMM yyyy", { locale: es });

  return (
    <div className="space-y-6">
      {/* Hero Banner / Controls */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 bg-obsidian-900 border border-obsidian-800 p-6 rounded-2xl shadow-sm">
        <div>
          <div className="flex items-center flex-wrap gap-2.5">
            <h1 className="text-2xl font-extrabold text-obsidian-50 tracking-tight">
              Hola, esto requiere tu atención
            </h1>
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 px-2.5 py-1 rounded-full border border-emerald-500/20">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-ping" />
              En vivo
            </span>
            {resumen?.integra && (
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-obsidian-300 bg-obsidian-950 px-2.5 py-1 rounded-full border border-obsidian-800" title="La cadena de checadas no tiene alteraciones ni huecos (prueba plena, LFT art. 132 fr. XXXIV)">
                <ShieldCheck size={13} className="text-emerald-500" />
                Registro íntegro · {resumen.totalChecadas.toLocaleString('es-MX')} checadas
              </span>
            )}
          </div>
          <p className="text-obsidian-400 text-sm font-medium capitalize mt-1">{todayStr}</p>
        </div>

        <div className="flex items-center gap-3 w-full md:w-auto">
          <div className="relative flex-1 md:w-64">
            <Building2 className="absolute left-3.5 top-1/2 -translate-y-1/2 text-obsidian-400" size={16} />
            <select 
              value={selectedArea}
              onChange={(e) => setSelectedArea(e.target.value)}
              className="w-full pl-10 pr-4 py-2.5 bg-obsidian-950 border border-obsidian-800 rounded-xl text-obsidian-100 text-sm font-semibold focus:ring-2 focus:ring-gold-500 outline-none transition-all"
            >
              <option value="">Todos los Departamentos</option>
              {areas.map(a => (
                <option key={a.id} value={a.id}>{a.nombre_area}</option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Modern KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-5">
        <div className="bg-obsidian-900 border border-obsidian-800 p-4 sm:p-6 rounded-2xl shadow-sm hover:border-gold-500/40 transition-all">
          <div className="flex justify-between items-center">
            <span className="text-obsidian-400 text-xs font-semibold uppercase tracking-wider">Asistencias Hoy</span>
            <div className="w-10 h-10 rounded-xl bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 flex items-center justify-center">
              <CheckCircle size={20} />
            </div>
          </div>
          <p className="font-mono tabular-nums text-2xl sm:text-3xl font-bold text-obsidian-50 mt-3">{stats.asistencias_hoy}</p>
          <p className="text-xs text-obsidian-400 mt-1">Registros de entrada válidos</p>
        </div>

        <div className="bg-obsidian-900 border border-obsidian-800 p-4 sm:p-6 rounded-2xl shadow-sm hover:border-gold-500/40 transition-all">
          <div className="flex justify-between items-center">
            <span className="text-obsidian-400 text-xs font-semibold uppercase tracking-wider">Retardos</span>
            <div className="w-10 h-10 rounded-xl bg-amber-500/10 text-amber-600 dark:text-amber-400 flex items-center justify-center">
              <Clock size={20} />
            </div>
          </div>
          <p className="font-mono tabular-nums text-2xl sm:text-3xl font-bold text-amber-600 dark:text-amber-400 mt-3">{stats.retardos_hoy}</p>
          <p className="text-xs text-obsidian-400 mt-1">Fuera de tolerancia de turno</p>
        </div>

        <div className="bg-obsidian-900 border border-obsidian-800 p-4 sm:p-6 rounded-2xl shadow-sm hover:border-gold-500/40 transition-all">
          <div className="flex justify-between items-center">
            <span className="text-obsidian-400 text-xs font-semibold uppercase tracking-wider">Ausencias / Faltas</span>
            <div className="w-10 h-10 rounded-xl bg-red-500/10 text-red-600 dark:text-red-400 flex items-center justify-center">
              <AlertCircle size={20} />
            </div>
          </div>
          <p className="font-mono tabular-nums text-2xl sm:text-3xl font-bold text-red-600 dark:text-red-400 mt-3">{stats.faltas_hoy}</p>
          <p className="text-xs text-obsidian-400 mt-1">Sin marcaje registrado hoy</p>
        </div>

        <div className="bg-obsidian-900 border border-obsidian-800 p-4 sm:p-6 rounded-2xl shadow-sm hover:border-gold-500/40 transition-all">
          <div className="flex justify-between items-center">
            <span className="text-obsidian-400 text-xs font-semibold uppercase tracking-wider">Plantilla Activa</span>
            <div className="w-10 h-10 rounded-xl bg-gold-500/15 text-gold-500 flex items-center justify-center">
              <Activity size={20} />
            </div>
          </div>
          <p className="font-mono tabular-nums text-2xl sm:text-3xl font-bold text-gold-500 mt-3">{stats.empleados_totales}</p>
          <p className="text-xs text-obsidian-400 mt-1">Colaboradores dados de alta</p>
        </div>
      </div>

      {/* Requiere atención / Cumplimiento / En turno ahora */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <TarjetaInicio icono={AlertTriangle} titulo="Requiere atención" tono="rojo"
          conteo={(stats.faltas_hoy ? 1 : 0) + (resumen?.jornada?.length || 0) + (resumen?.alertasReloj?.filter(a => a.nivel === 'rojo').length || 0) + (resumen?.diferidasSinRevisar ? 1 : 0)}
          vacio="Nada urgente por ahora.">
          {stats.faltas_hoy > 0 && (
            <FilaInicio icono={AlertCircle} titulo={`${stats.faltas_hoy} sin checar entrada hoy`} detalle="Posibles faltas · revisar en Jornada"
              pill={<Badge tono="rojo">Falta</Badge>} onClick={() => navigate('/jornada')} />
          )}
          {(resumen?.jornada || []).map((j) => (
            <FilaInicio key={j.empleado_id || j.empleado} inicial={j.empleado.split(' ').map(w => w[0]).slice(0, 2).join('')}
              titulo={j.empleado} detalle={`${j.area || ''} · ${j.alerta}`} pill={<Badge tono="ambar">Jornada</Badge>} onClick={() => navigate('/jornada')} />
          ))}
          {(resumen?.alertasReloj || []).filter(a => a.nivel === 'rojo').map((a, i) => (
            <FilaInicio key={`r${i}`} icono={AlertTriangle} titulo="Reloj o servidor" detalle={a.texto}
              pill={<Badge tono="rojo">Reloj</Badge>} onClick={() => navigate('/relojes')} />
          ))}
          {resumen?.diferidasSinRevisar > 0 && (
            <FilaInicio icono={Hourglass} titulo={`${resumen.diferidasSinRevisar} checadas diferidas`} detalle="Llegaron tarde del reloj · revisar en Auditoría"
              pill={<Badge tono="ambar">Diferida</Badge>} onClick={() => navigate('/auditoria')} />
          )}
        </TarjetaInicio>

        <TarjetaInicio icono={FileSignature} titulo="Cumplimiento (LFT)" tono="ambar"
          conteo={(resumen?.acuerdosPendientes || 0) + (resumen?.acuerdosViejos || 0)}
          vacio="Acuerdos al día y registro íntegro.">
          {resumen?.acuerdosPendientes > 0 && (
            <FilaInicio icono={FileSignature} titulo={`${resumen.acuerdosPendientes} sin acuerdo firmado`} detalle="Registro electrónico de jornada"
              pill={<Badge tono="ambar">Firmar</Badge>} onClick={() => navigate('/directorio')} />
          )}
          {resumen?.acuerdosViejos > 0 && (
            <FilaInicio icono={FileSignature} titulo={`${resumen.acuerdosViejos} acuerdo${resumen.acuerdosViejos > 1 ? 's' : ''} por actualizar`} detalle="Cambió el horario o el texto"
              pill={<Badge tono="ambar">Actualizar</Badge>} onClick={() => navigate('/directorio')} />
          )}
          {resumen?.integra && (
            <FilaInicio icono={ShieldCheck} titulo="Registro íntegro" detalle={`${resumen.totalChecadas.toLocaleString('es-MX')} checadas verificadas, sin alteraciones`}
              pill={<Badge tono="verde">Verificado</Badge>} onClick={() => navigate('/auditoria')} />
          )}
        </TarjetaInicio>

        <TarjetaInicio icono={Users} titulo="En turno ahora" tono="verde" conteo={enTurno.length}
          vacio="Nadie ha checado entrada hoy todavía.">
          {enTurno.slice(0, 8).map((r) => (
            <FilaInicio key={r.id} inicial={r.nombre_empleado.charAt(0)} titulo={r.nombre_empleado}
              detalle={`Último registro ${format(new Date(r.timestamp_checada), 'HH:mm')}`}
              pill={<Badge tono={r.tipo_registro === '2' ? 'ambar' : 'verde'}>{r.tipo_registro === '2' ? 'En comida' : 'En turno'}</Badge>} />
          ))}
        </TarjetaInicio>
      </div>

      {/* Live Feed Table */}
      <div className="bg-obsidian-900 rounded-2xl border border-obsidian-800 shadow-sm overflow-hidden">
        <div className="p-6 border-b border-obsidian-800 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div>
            <h3 className="text-base font-bold text-obsidian-50">Flujo de Checadas en Tiempo Real</h3>
            <p className="text-xs text-obsidian-400 mt-0.5">Actualización automática cada 10 segundos desde terminales biométricas</p>
          </div>
          <div className="flex w-full md:w-auto items-center gap-2">
          {puedeCorregir && (
            <button onClick={abrirAlta} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-obsidian-700 text-obsidian-200 text-xs font-semibold hover:border-gold-500 hover:text-gold-500 transition-colors whitespace-nowrap">
              <PlusCircle size={15} /> Checada olvidada
            </button>
          )}
          <div className="w-full md:w-72 relative">
             <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 text-obsidian-400" size={16} />
             <input 
               type="text" 
               placeholder="Buscar por nombre o ID..." 
               value={searchTerm}
               onChange={(e) => setSearchTerm(e.target.value)}
               className="w-full pl-10 pr-4 py-2 bg-obsidian-950 border border-obsidian-800 rounded-xl text-obsidian-100 text-sm focus:ring-2 focus:ring-gold-500 outline-none transition-all placeholder-obsidian-500"
             />
          </div>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="bg-obsidian-950/60 text-obsidian-400 text-xs font-semibold border-b border-obsidian-800">
              <tr>
                <th 
                  className="px-6 py-3.5 cursor-pointer hover:text-gold-500 transition-colors"
                  onClick={() => handleSort('nombre_empleado')}
                >
                  <div className="flex items-center space-x-1.5">
                    <span>Colaborador</span>
                    <ArrowUpDown size={13} className="opacity-60" />
                  </div>
                </th>
                <th 
                  className="px-6 py-3.5 cursor-pointer hover:text-gold-500 transition-colors"
                  onClick={() => handleSort('timestamp_checada')}
                >
                  <div className="flex items-center space-x-1.5">
                    <span>Fecha y Hora</span>
                    <ArrowUpDown size={13} className="opacity-60" />
                  </div>
                </th>
                <th className="px-6 py-3.5">Evento</th>
                {puedeCorregir && <th className="px-6 py-3.5 text-right">Acciones</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-800/70">
              {loading ? (
                <tr>
                  <td colSpan={puedeCorregir ? 4 : 3} className="px-6 py-12 text-center text-obsidian-400 text-sm">
                    Sincronizando registros recientes...
                  </td>
                </tr>
              ) : sortedRecords.length > 0 ? (
                sortedRecords.map((reg) => (
                  <tr key={reg.id} className={`hover:bg-obsidian-950/50 transition-colors ${reg.estado !== 'vigente' ? 'opacity-55' : ''}`}>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <div className="flex items-center space-x-3.5">
                        <div className="w-10 h-10 bg-gold-500/10 text-gold-500 rounded-xl flex items-center justify-center font-bold text-sm border border-gold-500/20">
                          {reg.nombre_empleado.charAt(0)}
                        </div>
                        <div>
                          <p className="font-bold text-sm text-obsidian-50">{reg.nombre_empleado}</p>
                          <p className="text-xs text-obsidian-400 font-mono tabular-nums">PIN #{reg.id_reloj}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <div className="flex flex-col font-mono tabular-nums">
                        <span className={`text-sm font-bold text-obsidian-50 ${reg.estado !== 'vigente' ? 'line-through' : ''}`}>{format(new Date(reg.timestamp_checada), 'HH:mm:ss')}</span>
                        <span className="text-xs text-obsidian-400">{format(new Date(reg.timestamp_checada), 'dd/MM/yyyy')}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border ${
                        reg.tipo_registro === '0' 
                          ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/25' 
                          : reg.tipo_registro === '1'
                          ? 'bg-obsidian-950 text-obsidian-200 border-obsidian-700'
                          : reg.tipo_registro === '2'
                          ? 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/25'
                          : 'bg-gold-500/15 text-gold-600 dark:text-gold-400 border-gold-500/30'
                      }`}>
                        <span className={`w-1.5 h-1.5 rounded-full ${
                          reg.tipo_registro === '0' ? 'bg-emerald-500' : reg.tipo_registro === '1' ? 'bg-obsidian-400' : 'bg-amber-500'
                        }`} />
                        {reg.tipo_registro === '0' ? 'Entrada' : reg.tipo_registro === '1' ? 'Salida' : reg.tipo_registro === '2' ? 'Salida a Comer' : 'Regreso de Comer'}
                      </span>
                      <div className="flex flex-wrap gap-1 mt-1.5">
                        {reg.estado === 'anulada' && <Badge tono="rojo">Anulada</Badge>}
                        {reg.estado === 'reemplazada' && <Badge tono="ambar">Corregida</Badge>}
                        {reg.origen === 'correccion' && <Badge tono="azul" title="Capturada por RH con motivo; ver Auditoría">Por corrección</Badge>}
                        {reg.origen === 'kiosco' && <Badge tono="oro">Kiosco</Badge>}
                        {reg.diferida && <Badge tono="ambar" title={`El reloj la registró a las ${reg.hora_dispositivo ? format(new Date(reg.hora_dispositivo), 'HH:mm') : '?'} y llegó al servidor a las ${reg.hora_servidor ? format(new Date(reg.hora_servidor), 'HH:mm') : '?'}`}>Diferida</Badge>}
                      </div>
                    </td>
                    {puedeCorregir && (
                      <td className="px-6 py-4 text-right whitespace-nowrap">
                        {reg.estado === 'vigente' && (<>
                        <button 
                          onClick={() => setAccion({ modo: 'corregir', registro: reg })}
                          className="p-2 bg-obsidian-950 border border-obsidian-800 text-obsidian-300 rounded-xl hover:bg-gold-500 hover:text-white dark:hover:text-obsidian-950 hover:border-gold-500 transition-all mr-2"
                          title="Corregir (con motivo)"
                        >
                          <Edit size={15} />
                        </button>
                        <button 
                          onClick={() => setAccion({ modo: 'anular', registro: reg })}
                          className="p-2 bg-obsidian-950 border border-obsidian-800 text-red-500 rounded-xl hover:bg-red-500 hover:text-white hover:border-red-500 transition-all"
                          title="Anular (con motivo)"
                        >
                          <Ban size={15} />
                        </button>
                        </>)}
                      </td>
                    )}
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={puedeCorregir ? 4 : 3} className="px-6 py-12 text-center text-obsidian-400 text-sm">
                    No se encontraron registros recientes con el filtro actual.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {accion && (
        <CorreccionModal modo={accion.modo} registro={accion.registro} empleados={empleadosLista}
          onClose={() => setAccion(null)} onDone={fetchData} />
      )}
    </div>
  );
}

function ProtectedRoute({ children }) {
  const token = localStorage.getItem('token');
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

function MainLayout({ theme, toggleTheme }) {
  const location = useLocation();
  const navigate = useNavigate();
  const user = JSON.parse(localStorage.getItem('user') || '{}');
  
  const view = location.pathname.split('/')[1] || 'inicio';

  const setView = (newView) => {
    navigate(`/${newView === 'inicio' ? '' : newView}`);
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    navigate('/login');
  };

  const renderView = () => {
    const canAccess = (module) => {
      if (user.rol === 'ROOT') return true;
      if (module === 'inicio') return true;
      
      const permisosArr = user.permisos ? JSON.parse(user.permisos) : [];
      if (Array.isArray(permisosArr) && permisosArr.length > 0) {
        return permisosArr.includes(module);
      }

      return user.rol === 'ADMIN' || user.rol === 'RRHH';
    };

    switch (view) {
      case 'inicio': return <InicioView user={user} />;
      case 'empleados': 
        return canAccess('empleados') ? <DirectorioView user={user} /> : <Navigate to="/" />;
      case 'reportes': 
        return canAccess('reportes') ? <ReportesView /> : <Navigate to="/" />;
      case 'areas': 
        return canAccess('areas') ? <AreasView /> : <Navigate to="/" />;
      case 'horarios': 
        return canAccess('horarios') ? <HorariosView /> : <Navigate to="/" />;
      case 'jornada':
        return canAccess('jornada') ? <JornadaView user={user} /> : <Navigate to="/" />;
      case 'auditoria':
        return canAccess('auditoria') ? <AuditoriaView user={user} /> : <Navigate to="/" />;
      case 'relojes':
        return canAccess('relojes') ? <SistemaView user={user} /> : <Navigate to="/" />;
      case 'configuracion': 
        return canAccess('configuracion') ? <ConfiguracionView /> : <Navigate to="/" />;
      default: return <InicioView user={user} />;
    }
  };

  return (
    <DashboardLayout
      currentView={view}
      setView={setView}
      user={user}
      theme={theme}
      toggleTheme={toggleTheme}
      onLogout={handleLogout}
    >
      {renderView()}
    </DashboardLayout>
  );
}

function App() {
  const [theme, setTheme] = useState(() => {
    return localStorage.getItem('smartops_theme') || 'light';
  });

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    localStorage.setItem('smartops_theme', theme);
  }, [theme]);

  const toggleTheme = () => {
    setTheme(prev => (prev === 'dark' ? 'light' : 'dark'));
  };

  return (
    <Routes>
      <Route path="/login" element={<Login theme={theme} toggleTheme={toggleTheme} />} />
      <Route path="/kiosco" element={<KioscoView />} />
      <Route path="/*" element={
        <ProtectedRoute>
          <MainLayout theme={theme} toggleTheme={toggleTheme} />
        </ProtectedRoute>
      } />
    </Routes>
  );
}

export default App;
