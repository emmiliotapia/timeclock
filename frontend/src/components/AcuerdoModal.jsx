import React, { useEffect, useRef, useState } from 'react';
import { FileSignature, Download, KeyRound, PenLine, FileCheck2 } from 'lucide-react';
import api from '../api';
import { Modal, Badge, inputCls, labelCls, btnPrimario, btnSecundario, errorDe, descargar, fmtFechaHora } from './ui';

const MEDIOS = [
  { id: 'FIRMA', label: 'Firma en pantalla', icon: PenLine },
  { id: 'PIN', label: 'PIN personal', icon: KeyRound },
  { id: 'ACUSE', label: 'Acuse impreso', icon: FileCheck2 },
];

function Firma({ onChange }) {
  const ref = useRef(null);
  const dibujando = useRef(false);
  const vacio = useRef(true);

  const pos = (e) => {
    const r = ref.current.getBoundingClientRect();
    const p = e.touches ? e.touches[0] : e;
    return [((p.clientX - r.left) * ref.current.width) / r.width, ((p.clientY - r.top) * ref.current.height) / r.height];
  };
  const inicio = (e) => {
    e.preventDefault();
    dibujando.current = true;
    const ctx = ref.current.getContext('2d');
    ctx.beginPath();
    ctx.moveTo(...pos(e));
  };
  const mover = (e) => {
    if (!dibujando.current) return;
    e.preventDefault();
    const ctx = ref.current.getContext('2d');
    ctx.lineWidth = 2.5;
    ctx.lineCap = 'round';
    ctx.strokeStyle = '#111827';
    ctx.lineTo(...pos(e));
    ctx.stroke();
    vacio.current = false;
  };
  const fin = () => {
    if (!dibujando.current) return;
    dibujando.current = false;
    onChange(vacio.current ? null : ref.current.toDataURL('image/png'));
  };
  const limpiar = () => {
    ref.current.getContext('2d').clearRect(0, 0, ref.current.width, ref.current.height);
    vacio.current = true;
    onChange(null);
  };

  return (
    <div>
      <canvas ref={ref} width={600} height={180} className="w-full h-36 bg-white rounded-xl border border-obsidian-700 touch-none cursor-crosshair"
        onMouseDown={inicio} onMouseMove={mover} onMouseUp={fin} onMouseLeave={fin}
        onTouchStart={inicio} onTouchMove={mover} onTouchEnd={fin} aria-label="Área de firma" />
      <button type="button" onClick={limpiar} className="text-xs text-obsidian-400 hover:text-gold-500 mt-1">Borrar firma</button>
    </div>
  );
}

export default function AcuerdoModal({ empleado, onClose, onDone }) {
  const [borrador, setBorrador] = useState(null);
  const [historial, setHistorial] = useState([]);
  const [medio, setMedio] = useState('FIRMA');
  const [pin, setPin] = useState({ a: '', b: '' });
  const [firma, setFirma] = useState(null);
  const [acepta, setAcepta] = useState({ acuerdo: false, aviso: false, biometria: false });
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    api.get(`/empleados/${empleado.id}/acuerdo/borrador`, { params: { medio } }).then((r) => setBorrador(r.data));
  }, [empleado.id, medio]);
  useEffect(() => {
    api.get(`/empleados/${empleado.id}/acuerdos`).then((r) => setHistorial(r.data));
  }, [empleado.id]);

  const enviar = async (e) => {
    e.preventDefault();
    setError('');
    if (medio === 'PIN' && (pin.a.length < 4 || pin.a !== pin.b)) return setError('El PIN debe tener 4 a 6 dígitos y coincidir en ambos campos');
    if (medio === 'FIRMA' && !firma) return setError('Falta la firma del trabajador');
    setEnviando(true);
    try {
      await api.post(`/empleados/${empleado.id}/acuerdo`, {
        medio, pin: medio === 'PIN' ? pin.a : null, firma_png: medio === 'FIRMA' ? firma : null,
        acepta_acuerdo: acepta.acuerdo, acepta_aviso_privacidad: acepta.aviso, acepta_biometria: acepta.biometria,
      });
      onDone?.();
      onClose();
    } catch (err) {
      setError(errorDe(err, 'No se pudo guardar el acuerdo'));
    } finally {
      setEnviando(false);
    }
  };

  const estado = borrador?.estado;
  const listo = acepta.acuerdo && acepta.aviso && (!borrador?.usa_biometria || acepta.biometria);

  return (
    <Modal wide title="Acuerdo de registro de jornada y aviso de privacidad" subtitle={`${empleado.nombre_completo} · #${empleado.id_reloj}`} onClose={onClose}>
      {estado && (
        <div className="mb-4 flex items-center gap-2 text-sm">
          Estado actual:
          {estado.estado === 'vigente' && <Badge tono="verde">Vigente desde {fmtFechaHora(estado.aceptado_en)}</Badge>}
          {estado.estado === 'desactualizado' && <Badge tono="ambar">Desactualizado: {estado.motivo}</Badge>}
          {estado.estado === 'pendiente' && <Badge tono="rojo">Sin acuerdo firmado</Badge>}
        </div>
      )}

      <form onSubmit={enviar} className="space-y-5">
        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <p className={labelCls}>Acuerdo (art. 132 fr. XXXIV LFT)</p>
            <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-obsidian-200 bg-obsidian-950 border border-obsidian-800 rounded-xl p-4 h-64 overflow-y-auto">{borrador?.acuerdo || 'Cargando…'}</pre>
          </div>
          <div>
            <p className={labelCls}>Aviso de privacidad (LFPDPPP)</p>
            <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-obsidian-200 bg-obsidian-950 border border-obsidian-800 rounded-xl p-4 h-64 overflow-y-auto">{borrador?.aviso || 'Cargando…'}</pre>
          </div>
        </div>

        <div className="space-y-2 text-sm text-obsidian-100">
          <label className="flex gap-2.5 items-start cursor-pointer"><input type="checkbox" className="mt-0.5 w-4 h-4 accent-amber-500" checked={acepta.acuerdo} onChange={(e) => setAcepta({ ...acepta, acuerdo: e.target.checked })} />El trabajador acepta el medio de registro electrónico y el horario pactado.</label>
          <label className="flex gap-2.5 items-start cursor-pointer"><input type="checkbox" className="mt-0.5 w-4 h-4 accent-amber-500" checked={acepta.aviso} onChange={(e) => setAcepta({ ...acepta, aviso: e.target.checked })} />Leyó y acepta el aviso de privacidad.</label>
          {borrador?.usa_biometria && (
            <label className="flex gap-2.5 items-start cursor-pointer"><input type="checkbox" className="mt-0.5 w-4 h-4 accent-amber-500" checked={acepta.biometria} onChange={(e) => setAcepta({ ...acepta, biometria: e.target.checked })} />Da su consentimiento expreso para el uso de su huella en el reloj checador (se guarda solo como plantilla cifrada en el dispositivo).</label>
          )}
        </div>

        <div>
          <p className={labelCls}>Cómo acepta</p>
          <div className="grid grid-cols-3 gap-2">
            {MEDIOS.map(({ id, label, icon: Icon }) => (
              <button type="button" key={id} onClick={() => setMedio(id)}
                className={`flex items-center justify-center gap-2 py-2.5 rounded-xl border text-sm font-semibold transition ${medio === id ? 'border-gold-500 text-gold-500 bg-gold-500/10' : 'border-obsidian-700 text-obsidian-300 hover:border-obsidian-500'}`}>
                <Icon size={15} /> {label}
              </button>
            ))}
          </div>
          <div className="mt-3">
            {medio === 'FIRMA' && <Firma onChange={setFirma} />}
            {medio === 'PIN' && (
              <div className="grid grid-cols-2 gap-3">
                <input type="password" inputMode="numeric" maxLength={6} placeholder="PIN (4 a 6 dígitos)" className={`${inputCls} font-mono`} value={pin.a} onChange={(e) => setPin({ ...pin, a: e.target.value.replace(/\D/g, '') })} />
                <input type="password" inputMode="numeric" maxLength={6} placeholder="Confirma el PIN" className={`${inputCls} font-mono`} value={pin.b} onChange={(e) => setPin({ ...pin, b: e.target.value.replace(/\D/g, '') })} />
                <p className="col-span-2 text-[11px] text-obsidian-500">El trabajador lo teclea él mismo. Se guarda cifrado y también se le pedirá en el kiosco.</p>
              </div>
            )}
            {medio === 'ACUSE' && <p className="text-xs text-obsidian-400">Se genera un folio. Imprime la constancia, que el trabajador la firme y archívala en su expediente.</p>}
          </div>
        </div>

        {error && <p className="text-sm text-red-500 font-medium" role="alert">{error}</p>}

        <div className="flex gap-3">
          <button type="button" onClick={onClose} className={`flex-1 ${btnSecundario}`}>Cancelar</button>
          <button type="submit" disabled={!listo || enviando} className={`flex-1 ${btnPrimario} inline-flex items-center justify-center gap-2`}>
            <FileSignature size={16} /> {enviando ? 'Guardando…' : 'Registrar aceptación'}
          </button>
        </div>
      </form>

      {historial.length > 0 && (
        <div className="mt-6 pt-5 border-t border-obsidian-800">
          <p className={labelCls}>Historial (no se borra)</p>
          <ul className="space-y-2">
            {historial.map((h) => (
              <li key={h.id} className="flex items-center justify-between gap-3 text-xs bg-obsidian-950 border border-obsidian-800 rounded-xl px-3.5 py-2.5">
                <span className="text-obsidian-200">
                  {fmtFechaHora(h.aceptado_en)} · {h.medio} · horario {h.horario?.hora_entrada}–{h.horario?.hora_salida}
                  <span className="block font-mono text-obsidian-500 mt-0.5">SHA-256 {h.texto_hash.slice(0, 20)}…</span>
                </span>
                <button onClick={() => descargar(`/acuerdos/${h.id}/constancia`, {}, 'acuerdo.pdf')} className="inline-flex items-center gap-1 text-gold-500 font-semibold hover:underline shrink-0">
                  <Download size={13} /> Constancia
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Modal>
  );
}
