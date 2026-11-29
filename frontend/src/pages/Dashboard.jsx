import { useState, useEffect } from 'react';
import { Navigate } from 'react-router-dom';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { Moon, Brain, BookOpen, Activity, Droplet, Utensils, Target, Heart, Sparkles } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import ChatbotBienestar from '../components/ChatbotBienestar';
import PatronBienestarCard from '../components/bienestar/PatronBienestarCard';

export default function Dashboard() {
  const { user } = useAuth();
  
  const [estadisticas, setEstadisticas] = useState({
    promedio_sueno: 0,
    promedio_estres: 0,
    promedio_estudio: 0,
    total_registros: 0
  });
  
  const [historialGrafico, setHistorialGrafico] = useState([]); 
  const [cargando, setCargando] = useState(true);
  
  // NUEVO: Estado para controlar el modal de bienvenida
  const [mostrarBienvenida, setMostrarBienvenida] = useState(false);

  useEffect(() => {
    // Si no es estudiante, evitamos hacer peticiones a la API y cortamos la carga
    if (user?.rol !== 'estudiante' && user?.rol !== 'user') {
      setCargando(false);
      return;
    }

    // LÓGICA DE BIENVENIDA PSICOLÓGICA
    // Revisamos si ya le dimos la bienvenida en esta sesión para no saturarlo
    const yaMostrada = sessionStorage.getItem('bienvenida_estudiante_mostrada');
    if (!yaMostrada) {
      setMostrarBienvenida(true);
      sessionStorage.setItem('bienvenida_estudiante_mostrada', 'true');
    }

    const cargarDatos = async () => {
      try {
        const resEstadisticas = await api.get('/bienestar/estadisticas');
        if (resEstadisticas.data) {
          setEstadisticas(resEstadisticas.data);
        }

        const resHistorial = await api.get('/bienestar/historial');
        if (resHistorial.data) {
          const datosGrafico = Array.isArray(resHistorial.data) ? resHistorial.data : (resHistorial.data.registros || []);
          setHistorialGrafico(datosGrafico);
        }
      } catch (error) {
        console.error("Error al cargar los datos del Dashboard:", error);
      } finally {
        setCargando(false);
      }
    };
    cargarDatos();
  }, [user]);

  // REDIRECCIONES DE SEGURIDAD
  if (user?.rol === 'admin' || user?.es_admin) {
    return <Navigate to="/admin/usuarios" replace />;
  }

  if (['psicologo', 'nutricionista', 'educador', 'especialista'].includes(user?.rol)) {
    return <Navigate to="/bienestar/especialistas" replace />;
  }

  if (cargando) {
    return (
      <div className="flex justify-center items-center h-64 text-slate-500 font-medium">
        Cargando tu panel de bienestar...
      </div>
    );
  }

  const ultimos7Dias = historialGrafico.slice(0, 7);
  const calcPromedio = (campo) => {
    if (ultimos7Dias.length === 0) return 0;
    const sum = ultimos7Dias.reduce((acc, curr) => acc + (curr[campo] || 0), 0);
    return (sum / ultimos7Dias.length).toFixed(1);
  };

  return (
    <div className="max-w-7xl mx-auto space-y-8 pb-10 relative">
      
      {/* NUEVO: Modal de Bienvenida Psicológica */}
      {mostrarBienvenida && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-sm px-4">
          <div className="bg-white p-8 md:p-10 rounded-3xl shadow-2xl max-w-lg w-full text-center transform transition-all animate-in fade-in zoom-in duration-300">
            <div className="w-20 h-20 bg-rose-50 text-rose-500 rounded-full flex items-center justify-center mx-auto mb-6 relative">
              <Heart className="w-10 h-10 fill-rose-100" />
              <Sparkles className="w-6 h-6 absolute -top-1 -right-1 text-amber-400" />
            </div>
            
            <h2 className="text-2xl font-extrabold text-slate-800 mb-4">
              ¡Qué alegría verte, {user?.nombre?.split(' ')[0] || 'estudiante'}!
            </h2>
            
            <div className="space-y-4 text-slate-600 text-base leading-relaxed mb-8">
              <p>
                Queremos recordarte que <strong>este es tu espacio seguro</strong>. No importa si hoy fue un día de grandes logros o si apenas tuviste energía para lo básico; ambas cosas están bien y son completamente válidas.
              </p>
              <p>
                El simple hecho de entrar aquí hoy demuestra que te importa tu bienestar. Respira profundo, ve a tu propio ritmo y recuerda que estamos aquí para acompañarte, un paso a la vez. 💙
              </p>
            </div>
            
            <button
              onClick={() => setMostrarBienvenida(false)}
              className="w-full bg-slate-800 text-white font-bold py-3.5 px-4 rounded-xl hover:bg-slate-900 transition-all shadow-lg hover:shadow-xl transform hover:-translate-y-0.5"
            >
              Empezar mi día
            </button>
          </div>
        </div>
      )}

      {/* Encabezado */}
      <div>
        <h1 className="text-2xl font-bold text-slate-800">Panel Principal</h1>
        <p className="text-slate-500">Resumen integral transdisciplinario de tus métricas recientes.</p>
      </div>


      {/* Tarjetas de Métricas Originales */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center gap-4 hover:shadow-md transition-shadow">
          <div className="p-3 bg-indigo-50 text-indigo-600 rounded-xl"><Moon className="w-6 h-6" /></div>
          <div>
            <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Promedio Sueño</p>
            <p className="text-2xl font-bold text-slate-800">{estadisticas.promedio_sueno} hrs</p>
          </div>
        </div>
        
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center gap-4 hover:shadow-md transition-shadow">
          <div className="p-3 bg-orange-50 text-orange-600 rounded-xl"><Brain className="w-6 h-6" /></div>
          <div>
            <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Promedio Estrés</p>
            <p className="text-2xl font-bold text-slate-800">{estadisticas.promedio_estres} / 10</p>
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center gap-4 hover:shadow-md transition-shadow">
          <div className="p-3 bg-emerald-50 text-emerald-600 rounded-xl"><BookOpen className="w-6 h-6" /></div>
          <div>
            <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Promedio Estudio</p>
            <p className="text-2xl font-bold text-slate-800">{estadisticas.promedio_estudio} hrs</p>
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center gap-4 hover:shadow-md transition-shadow">
          <div className="p-3 bg-sky-50 text-sky-600 rounded-xl"><Activity className="w-6 h-6" /></div>
          <div>
            <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Registros Totales</p>
            <p className="text-2xl font-bold text-slate-800">{estadisticas.total_registros}</p>
          </div>
        </div>
      </div>

      {/* Fila Transdisciplinaria */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
         <div className="bg-green-50/50 p-4 rounded-xl border border-green-100 flex justify-between items-center">
            <div>
              <p className="text-xs font-bold text-green-600 uppercase tracking-wider mb-1">Nutrición (Promedio)</p>
              <p className="text-lg font-bold text-slate-700">{calcPromedio('comidas_realizadas')} Comidas</p>
            </div>
            <Utensils className="text-green-500 w-8 h-8 opacity-50" />
         </div>
         <div className="bg-blue-50/50 p-4 rounded-xl border border-blue-100 flex justify-between items-center">
            <div>
              <p className="text-xs font-bold text-blue-600 uppercase tracking-wider mb-1">Hidratación (Promedio)</p>
              <p className="text-lg font-bold text-slate-700">{calcPromedio('vasos_agua')} Vasos/día</p>
            </div>
            <Droplet className="text-blue-500 w-8 h-8 opacity-50" />
         </div>
         <div className="bg-orange-50/50 p-4 rounded-xl border border-orange-100 flex justify-between items-center">
            <div>
              <p className="text-xs font-bold text-orange-600 uppercase tracking-wider mb-1">C. de la Educación</p>
              <p className="text-lg font-bold text-slate-700">{calcPromedio('nivel_concentracion')} /10 Concentración</p>
            </div>
            <Target className="text-orange-500 w-8 h-8 opacity-50" />
         </div>
      </div>

      <PatronBienestarCard registros={ultimos7Dias} />

      {/* Gráfico de Evolución Temporal */}
      <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
        <h3 className="text-lg font-bold text-slate-800 mb-6">Evolución Temporal</h3>
        <div className="h-[300px] w-full">
          {historialGrafico.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={historialGrafico} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="fecha" stroke="#94a3b8" fontSize={12} tickLine={false} axisLine={false} />
                <YAxis stroke="#94a3b8" fontSize={12} tickLine={false} axisLine={false} />
                <Tooltip contentStyle={{ borderRadius: '12px', border: 'none', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }} />
                <Legend iconType="circle" wrapperStyle={{ fontSize: '13px', paddingTop: '20px' }} />
                <Line type="monotone" name="Estrés (1-10)" dataKey="nivel_estres" stroke="#f59e0b" strokeWidth={2} dot={{ r: 4 }} activeDot={{ r: 6 }} />
                <Line type="monotone" name="Estudio (hrs)" dataKey="horas_estudio" stroke="#10b981" strokeWidth={2} dot={{ r: 4 }} activeDot={{ r: 6 }} />
                <Line type="monotone" name="Sueño (hrs)" dataKey="horas_sueno" stroke="#6366f1" strokeWidth={2} dot={{ r: 4 }} activeDot={{ r: 6 }} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
             <div className="flex h-full items-center justify-center text-slate-400 text-sm">
               Agrega un nuevo registro para ver tu evolución gráfica.
             </div>
          )}
        </div>
      </div>

      <div className="mt-8">
        <ChatbotBienestar />
      </div>

    </div>
  );
}