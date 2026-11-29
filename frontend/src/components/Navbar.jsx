import { useState } from 'react';
import { LogOut, Moon, Sparkles } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function Navbar() {
  const { user, logout } = useAuth();
  
  const [mostrarDespedida, setMostrarDespedida] = useState(false);

  const nombreUsuario = user?.nombre || 'Usuario';
  const correoUsuario = user?.sub || user?.email || 'Cargando...';
  const inicial = nombreUsuario.charAt(0).toUpperCase();

  // Función para cerrar sesión definitivamente
  const confirmarSalida = () => {
    sessionStorage.removeItem('bienvenida_estudiante_mostrada');
    logout();
  };

  // NUEVO: Interceptamos el clic para decidir qué hacer según el rol
  const handleLogoutClick = () => {
    // Si el usuario es un estudiante, mostramos el modal psicológico
    if (user?.rol === 'estudiante' || user?.rol === 'user' || !user?.rol) {
      setMostrarDespedida(true);
    } else {
      // Si es especialista o administrador, sale directo sin preguntar
      confirmarSalida();
    }
  };

  return (
    <>
      {/* Modal Psicológico de Despedida (Solo Estudiantes) */}
      {mostrarDespedida && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/50 backdrop-blur-sm px-4">
          <div className="bg-white p-8 md:p-10 rounded-3xl shadow-2xl max-w-md w-full text-center transform transition-all animate-in fade-in zoom-in duration-300">
            
            <div className="w-20 h-20 bg-indigo-50 text-indigo-500 rounded-full flex items-center justify-center mx-auto mb-6 relative">
              <Moon className="w-10 h-10 fill-indigo-100" />
              <Sparkles className="w-6 h-6 absolute -top-1 -right-1 text-amber-400" />
            </div>
            
            <h2 className="text-2xl font-extrabold text-slate-800 mb-4">
              ¡Hasta pronto, {nombreUsuario.split(' ')[0]}!
            </h2>
            
            <div className="space-y-4 text-slate-600 text-base leading-relaxed mb-8">
              <p>
                Gracias por dedicar unos minutos de tu día a registrar cómo te sientes. Recuerda que <strong>el descanso es tan importante como el esfuerzo académico</strong>.
              </p>
              <p>
                Desconéctate de las pantallas, recarga tus energías y sé amable contigo mismo. ¡Aquí estaremos cuando decidas volver! 🌙
              </p>
            </div>
            
            <div className="flex gap-3">
              <button
                onClick={() => setMostrarDespedida(false)}
                className="flex-1 bg-slate-100 text-slate-600 font-bold py-3.5 px-4 rounded-xl hover:bg-slate-200 transition-colors"
              >
                Quedarme
              </button>
              <button
                onClick={confirmarSalida}
                className="flex-1 bg-indigo-600 text-white font-bold py-3.5 px-4 rounded-xl hover:bg-indigo-700 transition-all shadow-lg hover:shadow-xl transform hover:-translate-y-0.5"
              >
                Cerrar Sesión
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Navbar Original */}
      <header className="bg-white border-b border-slate-200 h-16 flex items-center justify-between px-6">
        
        <div className="flex items-center gap-4">
          <span className="text-slate-600 font-medium">
            Bienvenido, <span className="font-bold text-slate-800 text-lg">{nombreUsuario}</span>
          </span>
        </div>
        
        <div className="flex items-center gap-5">
          <div className="flex items-center gap-3">
            <div className="text-right hidden md:block">
              <p className="text-sm font-semibold text-slate-700">{nombreUsuario}</p>
              <p className="text-xs text-slate-500">{correoUsuario}</p>
            </div>
            <div className="w-10 h-10 bg-sky-100 text-sky-600 rounded-full flex items-center justify-center font-bold text-lg">
              {inicial}
            </div>
          </div>
          
          <div className="w-px h-8 bg-slate-200"></div>

          <button 
            onClick={handleLogoutClick} // AHORA EJECUTA LA VALIDACIÓN DE ROL
            className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors flex items-center gap-2"
            title="Cerrar Sesión"
          >
            <LogOut className="w-5 h-5" />
          </button>
        </div>
      </header>
    </>
  );
}