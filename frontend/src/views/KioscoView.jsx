import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { CheckCircle2, Delete, Fingerprint, LogIn, Search, ShieldCheck } from 'lucide-react';
import { EMPRESA_NOMBRE, LOGO_URL } from '../brand';

const http = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/api' });

export default function KioscoView() {
  const [ahora, setAhora] = useState(new Date());
  const [config, setConfig] = useState(null);
  const [numero, setNumero] = useState('');
  const [pin, setPin] = useState('');
  const [pidePin, setPidePin] = useState(false);
  const [resultado, setResultado] = useState(null);
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [empleados, setEmpleados] = useState([]);
  const [busqueda, setBusqueda] = useState('');

  useEffect(() => {
    const t = setInterval(() => setAhora(new Date()), 1000);
    http.get('/config/publica').then((r) => {
      setConfig(r.data);
      if (r.data.modo_demo) http.get('/kiosco/empleados').then((e) => setEmpleados(e.data)).catch(() => {});
    }).catch(() => setConfig({ kiosco: false }));
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    if (!resultado) return;
    const t = setTimeout(() => { setResultado(null); setNumero(''); setPin(''); setPidePin(false); }, 6000);
    return () => clearTimeout(t);
  }, [resultado]);

  const checar = async (idReloj = numero) => {
    if (!idReloj) return;
    setError('');
    setEnviando(true);
    try {
      const r = await http.post('/kiosco/checar', { id_reloj: idReloj, pin: pin || null });
      setResultado(r.data);
    } catch (e) {
      if (e.response?.status === 401) {
        setPidePin(true);
        setNumero(idReloj);
        setError(pin ? 'PIN incorrecto' : 'Escribe tu PIN');
      } else {
        setError(e.response?.data?.detail || 'No se pudo registrar');
      }
    } finally {
      setEnviando(false);
    }
  };

  const tecla = (k) => {
    setError('');
    const set = pidePin ? setPin : setNumero;
    const val = pidePin ? pin : numero;
    if (k === 'borrar') set(val.slice(0, -1));
    else if (val.length < 8) set(val + k);
  };

  const filtrados = useMemo(() => {
    const b = busqueda.toLowerCase();
    return empleados.filter((e) => !b || e.nombre.toLowerCase().includes(b) || e.id_reloj.includes(b)).slice(0, 8);
  }, [empleados, busqueda]);

  if (config && !config.kiosco) {
    return <div className="min-h-screen bg-obsidian-950 text-obsidian-300 flex items-center justify-center">El kiosco no está habilitado.</div>;
  }

  return (
    <div className="min-h-screen bg-obsidian-950 text-obsidian-50 flex flex-col">
      <header className="flex items-center justify-between px-6 py-4 border-b border-obsidian-800">
        <div className="flex items-center gap-3">
          <img src={LOGO_URL} alt="" className="w-9 h-9 p-1 rounded-lg dark:bg-white" />
          <div>
            <p className="font-extrabold leading-none">{config?.empresa || EMPRESA_NOMBRE}</p>
            <p className="text-[11px] text-obsidian-400 mt-1">Registro electrónico de jornada</p>
          </div>
        </div>
        <Link to="/login" className="inline-flex items-center gap-1.5 text-xs font-semibold text-obsidian-300 hover:text-gold-500">
          <LogIn size={14} /> Panel de RH
        </Link>
      </header>

      <main className="flex-1 grid lg:grid-cols-2 gap-8 p-6 lg:p-10 max-w-6xl w-full mx-auto items-start">
        <section className="flex flex-col items-center">
          <p className="font-mono tabular-nums text-6xl md:text-7xl font-bold tracking-tight">{ahora.toLocaleTimeString('es-MX', { hour12: false })}</p>
          <p className="text-obsidian-400 capitalize mt-2">{ahora.toLocaleDateString('es-MX', { weekday: 'long', day: 'numeric', month: 'long' })}</p>
          <p className="text-[11px] text-obsidian-500 mt-1 flex items-center gap-1"><ShieldCheck size={12} /> La hora que cuenta es la del servidor, no la de esta pantalla</p>

          {resultado ? (
            <div className="mt-10 w-full max-w-sm bg-emerald-500/10 border border-emerald-500/30 rounded-3xl p-8 text-center" role="status">
              <CheckCircle2 size={56} className="mx-auto text-emerald-500" />
              <p className="mt-4 text-2xl font-extrabold">{resultado.tipo}</p>
              <p className="text-obsidian-200 mt-1">{resultado.empleado}</p>
              <p className="font-mono tabular-nums text-3xl font-bold mt-4">{resultado.hora}</p>
              <p className="text-xs text-obsidian-400 mt-1">{resultado.fecha} · Folio {resultado.folio}</p>
            </div>
          ) : (
            <div className="mt-8 w-full max-w-sm">
              <label className="block text-center text-sm text-obsidian-300 mb-2">{pidePin ? `PIN de #${numero}` : 'Número de empleado'}</label>
              <div className="h-16 rounded-2xl bg-obsidian-900 border border-obsidian-700 flex items-center justify-center font-mono text-3xl tracking-[0.3em]">
                {pidePin ? '•'.repeat(pin.length) : numero || <span className="text-obsidian-600 text-lg tracking-normal">— — —</span>}
              </div>
              {error && <p className="text-center text-sm text-red-500 mt-2 font-medium" role="alert">{error}</p>}
              <div className="grid grid-cols-3 gap-3 mt-5">
                {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((k) => (
                  <button key={k} onClick={() => tecla(k)} className="h-16 rounded-2xl bg-obsidian-900 border border-obsidian-800 text-2xl font-bold hover:border-gold-500 active:scale-95 transition">{k}</button>
                ))}
                <button onClick={() => tecla('borrar')} className="h-16 rounded-2xl bg-obsidian-900 border border-obsidian-800 flex items-center justify-center hover:border-gold-500" aria-label="Borrar"><Delete /></button>
                <button onClick={() => tecla('0')} className="h-16 rounded-2xl bg-obsidian-900 border border-obsidian-800 text-2xl font-bold hover:border-gold-500">0</button>
                <button onClick={() => checar()} disabled={enviando || !numero} className="h-16 rounded-2xl bg-gold-500 text-obsidian-950 font-extrabold flex items-center justify-center gap-1.5 disabled:opacity-40">
                  <Fingerprint size={20} /> Checar
                </button>
              </div>
            </div>
          )}
        </section>

        {config?.modo_demo && (
          <section className="bg-obsidian-900 border border-obsidian-800 rounded-3xl p-6">
            <p className="text-xs font-semibold uppercase tracking-wider text-gold-500">Modo demo</p>
            <h2 className="text-xl font-bold mt-1">Checa como cualquier trabajador</h2>
            <p className="text-sm text-obsidian-400 mt-1">Elige a alguien y tu checada aparece en el Panel en Vivo con su folio de integridad. El sistema decide si es entrada, comida o salida según lo que ya checó hoy.</p>
            <div className="relative mt-4">
              <Search size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-obsidian-400" />
              <input value={busqueda} onChange={(e) => setBusqueda(e.target.value)} placeholder="Buscar nombre o número"
                className="w-full pl-10 pr-4 py-2.5 bg-obsidian-950 border border-obsidian-700 rounded-xl text-sm outline-none focus:ring-2 focus:ring-gold-500" />
            </div>
            <ul className="mt-3 divide-y divide-obsidian-800">
              {filtrados.map((e) => (
                <li key={e.id_reloj}>
                  <button onClick={() => checar(e.id_reloj)} disabled={enviando} className="w-full flex items-center justify-between py-2.5 text-left hover:text-gold-500">
                    <span><span className="font-semibold">{e.nombre}</span><span className="block text-xs text-obsidian-400">{e.puesto} · {e.area}</span></span>
                    <span className="font-mono text-sm text-obsidian-400">#{e.id_reloj}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </div>
  );
}
