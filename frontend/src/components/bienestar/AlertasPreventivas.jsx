import { useState, useEffect } from 'react';
import { AlertTriangle, Info, CheckCircle2 } from 'lucide-react';
import api from '../../services/api';

export default function AlertasPreventivas() {
  const [alertas, setAlertas] = useState([]);
  const [cargando, setCargando] = useState(true);

  useEffect(() => {
    cargarAlertas();
  }, []);

  const cargarAlertas = async () => {
    try {
      setCargando(true);
      // Consumimos el endpoint unificado de alertas del estudiante
      const res = await api.get('/api/ai/alertas/');
      
      // Filtramos solo las alertas no leídas (leida === false)
      const alertasActivas = (res.data || []).filter(a => !a.leida);
      setAlertas(alertasActivas);
    } catch (error) {
      console.error("Error al cargar alertas preventivas:", error);
    } finally {
      setCargando(false);
    }
  };

  const marcarComoLeida = async (alertaId) => {
    try {
      await api.patch(`/api/ai/alertas/${alertaId}/leida`);
      // Quitamos la alerta atendida de la vista inmediatamente
      setAlertas(prev => prev.filter(a => a.id !== alertaId));
    } catch (error) {
      console.error("Error al marcar alerta como leída:", error);
    }
  };

  if (cargando || alertas.length === 0) return null;
  const alerta = alertas[0];

  const esCritica = alerta.requiere_apoyo_profesional || alerta.nivel === 'alto';

  return (
    <div className={`relative p-5 rounded-2xl border flex gap-4 items-start shadow-sm mb-8 transition-all ${
      esCritica 
        ? 'bg-rose-50 border-rose-200 text-rose-950' 
        : 'bg-amber-50 border-amber-200 text-amber-950'
    }`}>
      
      <div className={`p-2.5 rounded-full mt-1 ${esCritica ? 'bg-rose-100 text-rose-600' : 'bg-amber-100 text-amber-600'}`}>
        <AlertTriangle className="w-6 h-6" />
      </div>
      
      <div className="flex-1 space-y-3">
        <div className="flex items-start justify-between gap-4">
          <div>
            <span className={`inline-block text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded mb-1 ${
              esCritica ? 'bg-rose-200/70 text-rose-800' : 'bg-amber-200/70 text-amber-800'
            }`}>
              {esCritica ? 'Apoyo Profesional Recomendado' : 'Aviso Preventivo'}
            </span>
            <h4 className="font-bold text-lg leading-tight">{alerta.titulo || "Alerta Detectada"}</h4>
          </div>
          
          <button
            type="button"
            onClick={() => marcarComoLeida(alerta.id)}
            className={`inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-xl border transition-colors shadow-sm ${
              esCritica 
                ? 'bg-white hover:bg-rose-100 text-rose-700 border-rose-200' 
                : 'bg-white hover:bg-amber-100 text-amber-700 border-amber-200'
            }`}
          >
            <CheckCircle2 className="w-4 h-4" />
            Entendido
          </button>
        </div>

        <p className="text-sm opacity-90 leading-relaxed">{alerta.descripcion}</p>
        
        <div className={`flex items-start gap-2 p-3 rounded-xl border ${
          esCritica ? 'bg-white/70 border-rose-200/60' : 'bg-white/70 border-amber-200/60'
        }`}>
          <Info className={`w-5 h-5 mt-0.5 flex-shrink-0 ${esCritica ? 'text-rose-600' : 'text-amber-600'}`} />
          <p className="text-sm font-medium">{alerta.recomendacion}</p>
        </div>

        <div className="flex flex-wrap gap-2 pt-1">
          {alerta.disciplinas?.map((disc, idx) => (
            <span key={idx} className={`text-[10px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-md border ${
              esCritica ? 'bg-rose-100/50 border-rose-200 text-rose-700' : 'bg-amber-100/50 border-amber-200 text-amber-700'
            }`}>
              {disc}
            </span>
          ))}
        </div>
      </div>
      
    </div>
  );
}