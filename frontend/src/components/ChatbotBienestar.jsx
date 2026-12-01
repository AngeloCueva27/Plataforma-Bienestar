import { useState, useRef, useEffect } from 'react';
import {
  Send,
  AlertTriangle,
  ShieldCheck,
  Bot,
  Loader2,
  MessageCircle,
  X,
  Trash2,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Info,
  Volume2,
  VolumeX,
  Play,
  Filter,
} from 'lucide-react';
import { aiService } from '../services/aiService';

const STORAGE_CONV_KEY = 'bienestar_ai_v1_conversacion_id';

const WELCOME_MESSAGE = {
  id: 'welcome',
  emisor: 'asistente',
  contenido:
    'Hola. Soy tu asistente de bienestar universitario. Puedo orientarte sobre hábitos saludables, manejo del estrés y estrategias de estudio con respaldo en guías autorizadas.',
  disciplinas: ['Bienestar Universitario'],
  fuentes: [],
};

const CATEGORIAS_OPCIONES = [
  { value: '', label: 'Todas las áreas (General)' },
  { value: 'bienestar_fisico', label: 'Físico y Nutrición' },
  { value: 'bienestar_emocional', label: 'Emocional y Psicológico' },
  { value: 'bienestar_academico', label: 'Académico y Estudio' },
];

function EstadoBadge({ estado }) {
  if (!estado || estado === 'fundamentada') return null;

  const estilos = {
    sin_informacion_suficiente: {
      clase: 'bg-amber-50 text-amber-700 border-amber-200',
      texto: 'Sin evidencia suficiente en guías',
    },
    bloqueada_seguridad: {
      clase: 'bg-rose-50 text-rose-700 border-rose-200',
      texto: 'Protocolo de seguridad activado',
    },
    servicio_no_disponible: {
      clase: 'bg-slate-100 text-slate-600 border-slate-200',
      texto: 'Servicio temporalmente no disponible',
    },
  };

  const info = estilos[estado];
  if (!info) return null;

  return (
    <div
      className={`inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full border mb-2 ${info.clase}`}
    >
      <Info className="w-3 h-3" />
      <span>{info.texto}</span>
    </div>
  );
}

function FuentesCitadas({ fuentes }) {
  const [abierto, setAbierto] = useState(false);

  if (!Array.isArray(fuentes) || fuentes.length === 0) return null;

  const tieneDemo = fuentes.some((f) => Boolean(f.es_demostracion));

  return (
    <div className="mt-2.5 pt-2 border-t border-slate-100">
      <button
        type="button"
        onClick={() => setAbierto((prev) => !prev)}
        className="w-full flex items-center justify-between text-[11px] font-semibold text-sky-700 hover:text-sky-800 transition-colors"
      >
        <span className="flex items-center gap-1.5">
          <BookOpen className="w-3.5 h-3.5" />
          Fuentes citadas ({fuentes.length})
          {tieneDemo && (
            <span className="text-[9px] font-semibold bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded">
              Demo
            </span>
          )}
        </span>
        {abierto ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
      </button>

      {abierto && (
        <div className="mt-2 space-y-2">
          {fuentes.map((f, idx) => {
            const similitudPct =
              typeof f.similitud === 'number' ? `${Math.round(f.similitud * 100)}%` : null;

            return (
              <div
                key={`${f.fragmento_id ?? idx}-${idx}`}
                className="bg-slate-50 border border-slate-200 rounded-xl p-2.5 text-[11px] text-slate-600 space-y-1"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="font-semibold text-slate-800 leading-snug">
                    {f.fragmento_id ? `[F${f.fragmento_id}] ` : ''}
                    {f.titulo_documento || 'Documento autorizado'}
                  </span>
                  {similitudPct && (
                    <span className="shrink-0 text-[10px] font-semibold bg-sky-100 text-sky-700 px-1.5 py-0.5 rounded">
                      {similitudPct}
                    </span>
                  )}
                </div>

                {f.es_demostracion && (
                  <div className="inline-block text-[9px] font-semibold bg-amber-100 text-amber-800 border border-amber-200 px-1.5 py-0.5 rounded">
                    Material de demostración
                  </div>
                )}

                {f.extracto && (
                  <p className="text-[10px] text-slate-500 italic leading-relaxed">
                    "{f.extracto}"
                  </p>
                )}

                <div className="flex flex-wrap gap-x-2 gap-y-0.5 text-[9px] text-slate-400 pt-0.5">
                  {f.fuente && <span>Fuente: {f.fuente}</span>}
                  {f.fecha_documento && <span>Fecha: {f.fecha_documento}</span>}
                  {f.licencia && <span>Licencia: {f.licencia}</span>}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function ChatbotBienestar() {
  const [isOpen, setIsOpen] = useState(false);
  const [mensaje, setMensaje] = useState('');
  const [categoriaSeleccionada, setCategoriaSeleccionada] = useState('');
  const [loading, setLoading] = useState(false);
  const [hablandoId, setHablandoId] = useState(null);
  const [conversacionId, setConversacionId] = useState(() => {
    const saved = localStorage.getItem(STORAGE_CONV_KEY);
    return saved ? Number(saved) : null;
  });
  const [chat, setChat] = useState([WELCOME_MESSAGE]);

  const mensajesEndRef = useRef(null);

  const scrollToBottom = () => {
    mensajesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    return () => {
      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  useEffect(() => {
    if (!isOpen && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
      setHablandoId(null);
    }
  }, [isOpen]);

  const toggleLecturaVoz = (id, texto) => {
    if (!('speechSynthesis' in window)) {
      alert('Tu navegador no soporta lectura por voz.');
      return;
    }

    const synth = window.speechSynthesis;

    if (hablandoId === id) {
      synth.cancel();
      setHablandoId(null);
      return;
    }

    synth.cancel();

    const utterance = new SpeechSynthesisUtterance(texto);
    utterance.lang = 'es-ES';
    utterance.rate = 1.0;

    utterance.onend = () => setHablandoId(null);
    utterance.onerror = () => setHablandoId(null);

    setHablandoId(id);
    synth.speak(utterance);
  };

  const reproducirUltimaRespuesta = () => {
    const mensajesAsistente = chat.filter((m) => m.emisor === 'asistente');
    if (mensajesAsistente.length === 0) return;
    const ultimo = mensajesAsistente[mensajesAsistente.length - 1];
    toggleLecturaVoz(ultimo.id, ultimo.contenido);
  };

  useEffect(() => {
    const cargarHistorial = async () => {
      if (!conversacionId) {
        setChat([WELCOME_MESSAGE]);
        return;
      }

      try {
        const data = await aiService.obtenerHistorialConversacion(conversacionId);
        if (data?.mensajes && data.mensajes.length > 0) {
          setChat(data.mensajes);
        } else {
          setChat([WELCOME_MESSAGE]);
        }
      } catch (error) {
        if (error?.response?.status === 404) {
          localStorage.removeItem(STORAGE_CONV_KEY);
          setConversacionId(null);
        }
        setChat([WELCOME_MESSAGE]);
      }
    };
    cargarHistorial();
  }, [conversacionId]);

  useEffect(() => {
    if (isOpen) {
      scrollToBottom();
    }
  }, [chat, loading, isOpen]);

  const enviarMensaje = async (e) => {
    e.preventDefault();
    if (!mensaje.trim() || loading) return;

    const textoUsuario = mensaje.trim();
    setMensaje('');

    const nuevoMsgUsuario = {
      id: `user-${Date.now()}`,
      emisor: 'usuario',
      contenido: textoUsuario,
    };
    setChat((prev) => [...prev, nuevoMsgUsuario]);
    setLoading(true);

    try {
      const data = await aiService.enviarMensajeChat(textoUsuario, {
        conversacionId,
        categoria: categoriaSeleccionada || null,
      });

      if (data.conversacion_id && data.conversacion_id !== conversacionId) {
        setConversacionId(data.conversacion_id);
        localStorage.setItem(STORAGE_CONV_KEY, String(data.conversacion_id));
      }

      const nuevoMsgAsistente = {
        id: data.mensaje_id || `assistant-${Date.now()}`,
        emisor: 'asistente',
        contenido: data.respuesta,
        estado: data.estado,
        disciplinas: data.disciplinas || [],
        fuentes: data.fuentes || [],
        requiere_apoyo_profesional: Boolean(data.requiere_apoyo_profesional),
      };

      setChat((prev) => [...prev, nuevoMsgAsistente]);
    } catch (error) {
      console.error('Error al consultar /api/v1/ai/chat:', error);
      const status = error?.response?.status;
      let textoError = 'Error de conexión. Intenta nuevamente más tarde.';

      if (status === 429) {
        textoError = 'Has realizado varias consultas seguidas. Espera un momento.';
      } else if (status === 401) {
        textoError = 'Tu sesión expiró. Vuelve a iniciar sesión.';
      } else if (status === 503 || status === 504) {
        textoError = 'El servicio de IA no responde en este momento.';
      }

      setChat((prev) => [
        ...prev,
        {
          id: `sys-${Date.now()}`,
          emisor: 'sistema',
          contenido: textoError,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const reiniciarChat = async () => {
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    setHablandoId(null);
    try {
      setLoading(true);
      try {
        await aiService.limpiarHistorial();
      } catch {
        // Ignorar si no aplica
      }
      localStorage.removeItem(STORAGE_CONV_KEY);
      setConversacionId(null);
      setChat([WELCOME_MESSAGE]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed bottom-6 right-6 z-50 flex flex-col items-end print:hidden">
      {/* VENTANA DEL CHAT */}
      <div
        className={`transition-all duration-300 transform origin-bottom-right mb-4 flex flex-col w-[390px] h-[610px] max-h-[85vh] max-w-[calc(100vw-2rem)] bg-white rounded-2xl border border-slate-200 shadow-2xl overflow-hidden ${
          isOpen ? 'scale-100 opacity-100' : 'scale-0 opacity-0 pointer-events-none'
        }`}
      >
        {/* Header */}
        <div className="bg-sky-50 border-b border-sky-100 p-4 flex items-center justify-between">
          <div className="flex items-center gap-3 text-sky-800 font-bold">
            <div className="p-2 bg-sky-100 rounded-lg">
              <Bot className="w-5 h-5 text-sky-600" />
            </div>
            <div>
              <p className="text-sm leading-tight">Asistente Virtual</p>
              <p className="text-[10px] font-normal text-sky-600">
                Respuestas fundamentadas con fuentes
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={reproducirUltimaRespuesta}
              title="Reproducir última respuesta"
              className="text-slate-400 hover:text-sky-600 transition-colors p-1"
            >
              <Play className="w-4 h-4 fill-current" />
            </button>

            <ShieldCheck className="w-5 h-5 text-emerald-500" title="Privado y Seguro" />

            <button
              type="button"
              onClick={reiniciarChat}
              title="Nueva Conversación"
              className="text-slate-400 hover:text-rose-500 transition-colors p-1"
            >
              <Trash2 className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={() => setIsOpen(false)}
              title="Cerrar chat"
              className="text-slate-400 hover:text-slate-600 transition-colors p-1"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* BARRA DE FILTRO POR CATEGORÍA */}
        <div className="bg-white border-b border-slate-100 px-4 py-2 flex items-center gap-2">
          <Filter className="w-3.5 h-3.5 text-slate-400 shrink-0" />
          <select
            value={categoriaSeleccionada}
            onChange={(e) => setCategoriaSeleccionada(e.target.value)}
            className="w-full text-xs bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500 transition-all font-medium"
          >
            {CATEGORIAS_OPCIONES.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        {/* Ventana de Mensajes */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-slate-50/50">
          <div className="text-center mb-2">
            <span className="text-[10px] text-slate-500 bg-white px-3 py-1 rounded-full border border-slate-200 shadow-sm">
              Orientación educativa. No constituye diagnóstico ni reemplaza atención profesional.
            </span>
          </div>

          {chat.map((msg) => (
            <div
              key={msg.id}
              className={`flex ${msg.emisor === 'usuario' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[88%] p-3.5 rounded-2xl shadow-sm relative group ${
                  msg.emisor === 'usuario'
                    ? 'bg-sky-600 text-white rounded-tr-none'
                    : msg.emisor === 'sistema'
                      ? 'bg-rose-50 border border-rose-200 text-rose-700'
                      : 'bg-white border border-slate-200 text-slate-700 rounded-tl-none'
                }`}
              >
                {msg.emisor === 'asistente' && msg.id !== 'welcome' && (
                  <button
                    type="button"
                    onClick={() => toggleLecturaVoz(msg.id, msg.contenido)}
                    className="absolute top-2 right-2 p-1 text-slate-400 hover:text-sky-600 transition-colors bg-white/80 rounded-full shadow-xs"
                    title={hablandoId === msg.id ? 'Detener lectura' : 'Escuchar respuesta'}
                  >
                    {hablandoId === msg.id ? (
                      <VolumeX className="w-3.5 h-3.5 text-rose-500 animate-pulse" />
                    ) : (
                      <Volume2 className="w-3.5 h-3.5" />
                    )}
                  </button>
                )}

                {msg.emisor === 'asistente' && <EstadoBadge estado={msg.estado} />}

                <p className="text-sm whitespace-pre-wrap leading-relaxed pr-5">
                  {msg.contenido}
                </p>

                {msg.disciplinas && msg.disciplinas.length > 0 && (
                  <div
                    className={`flex flex-wrap gap-1.5 mt-2 pt-2 border-t ${
                      msg.emisor === 'usuario' ? 'border-sky-500' : 'border-slate-100'
                    }`}
                  >
                    {msg.disciplinas.map((d) => (
                      <span
                        key={d}
                        className={`text-[9px] px-2 py-0.5 rounded-md font-medium uppercase tracking-wide ${
                          msg.emisor === 'usuario'
                            ? 'bg-sky-500 text-white'
                            : 'bg-slate-100 text-slate-500'
                        }`}
                      >
                        {d}
                      </span>
                    ))}
                  </div>
                )}

                {msg.emisor === 'asistente' && <FuentesCitadas fuentes={msg.fuentes} />}

                {msg.requiere_apoyo_profesional && (
                  <div className="mt-3 bg-rose-50 border border-rose-100 p-3 rounded-xl flex flex-col gap-2">
                    <div className="flex items-center gap-2 text-rose-600 text-xs font-bold">
                      <AlertTriangle className="w-4 h-4" /> Alerta de Bienestar
                    </div>
                    <p className="text-[11px] text-rose-700 leading-snug">
                      Si estás atravesando una emergencia, acude de inmediato al Servicio de
                      Psicología de Bienestar Universitario o llama a la línea de emergencias.
                    </p>
                  </div>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex justify-start">
              <div className="bg-white border border-slate-200 text-slate-500 p-3 rounded-2xl rounded-tl-none flex items-center gap-2 shadow-sm">
                <Loader2 className="w-4 h-4 animate-spin text-sky-500" />
                <span className="text-xs font-medium">Consultando guías autorizadas...</span>
              </div>
            </div>
          )}
          <div ref={mensajesEndRef} />
        </div>

        {/* Input de chat */}
        <form onSubmit={enviarMensaje} className="p-3 bg-white border-t border-slate-100 flex gap-2">
          <input
            type="text"
            value={mensaje}
            onChange={(e) => setMensaje(e.target.value)}
            maxLength={800}
            placeholder="Pregunta sobre sueño, estrés o estudio..."
            className="flex-1 px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-full focus:outline-none focus:ring-2 focus:ring-sky-500 focus:bg-white text-sm transition-all"
          />
          <button
            type="submit"
            disabled={loading || !mensaje.trim()}
            className="bg-sky-600 hover:bg-sky-700 disabled:bg-slate-300 text-white p-2.5 rounded-full transition-colors shadow-sm flex items-center justify-center min-w-[44px]"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      </div>

      {/* BOTÓN FLOTANTE */}
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="w-14 h-14 bg-sky-600 hover:bg-sky-700 text-white rounded-full shadow-lg shadow-sky-600/30 flex items-center justify-center transition-transform hover:scale-105 active:scale-95"
        title="Abrir Asistente de Bienestar"
      >
        {isOpen ? <X className="w-6 h-6" /> : <MessageCircle className="w-6 h-6" />}
      </button>
    </div>
  );
}