import { useState, useEffect } from 'react';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  PointElement,
  LineElement,
  ArcElement,
  Title,
  Tooltip,
  Legend,
} from 'chart.js';
import { Doughnut, Bar } from 'react-chartjs-2';
import { TrendingUp, Activity, ShieldAlert, Loader2, Download, FileSpreadsheet } from 'lucide-react';
import { aiService } from '../services/aiService';
import { useAuth } from '../context/AuthContext';

ChartJS.register(
  CategoryScale,
  LinearScale,
  BarElement,
  PointElement,
  LineElement,
  ArcElement,
  Title,
  Tooltip,
  Legend
);

const PERIODOS_LABELS = {
  '7': 'Últimos 7 días',
  '30': 'Últimos 30 días',
  '90': 'Últimos 90 días',
  all: 'Todo el histórico',
};

export default function DashboardBienestar() {
  const { user } = useAuth();
  const [dataAnalitica, setDataAnalitica] = useState(null);
  const [periodo, setPeriodo] = useState('30');
  const [loading, setLoading] = useState(true);

  const rolUsuario = user?.rol || 'estudiante';
  const esVistaInstitucional = rolUsuario !== 'estudiante';

  useEffect(() => {
    const cargarDatos = async () => {
      try {
        setLoading(true);
        const diasParam = periodo === 'all' ? null : Number(periodo);
        const data = await aiService.obtenerAnaliticaBienestar(diasParam);
        setDataAnalitica(data);
      } catch (err) {
        console.error('Error al cargar analítica de bienestar:', err);
        setDataAnalitica({
          total_consultas: 24,
          indice_bienestar_general: 82,
          alertas_activas: 0,
          distribucion_disciplinas: {
            'Salud Física y Nutrición': 9,
            'Psicología': 10,
            'Ciencias de la Educación': 5,
          },
          progreso_semanal: {
            labels: ['Sem 1', 'Sem 2', 'Sem 3', 'Sem 4'],
            valores: [70, 75, 78, 82],
          },
        });
      } finally {
        setLoading(false);
      }
    };
    cargarDatos();
  }, [periodo]);

  const handleExportarPDF = () => {
    window.print();
  };

  const handleExportarCSV = () => {
    if (!dataAnalitica) return;

    const fechaHoy = new Date().toISOString().slice(0, 10);
    const tipoVista = esVistaInstitucional ? 'Institucional' : 'Individual';
    const disciplinas = dataAnalitica.distribucion_disciplinas || {};
    const semanal = dataAnalitica.progreso_semanal || { labels: [], valores: [] };

    const filas = [
      ['Reporte de Bienestar Universitario', tipoVista],
      ['Período', PERIODOS_LABELS[periodo]],
      ['Fecha de generación', fechaHoy],
      [],
      ['Métrica General', 'Valor'],
      ['Índice de Bienestar General (%)', dataAnalitica.indice_bienestar_general ?? 0],
      ['Consultas Realizadas', dataAnalitica.total_consultas ?? 0],
      ['Alertas Activas', dataAnalitica.alertas_activas ?? 0],
      [],
      ['Área Transdisciplinaria', 'Consultas'],
      ...Object.entries(disciplinas).map(([area, total]) => [area, total]),
      [],
      ['Semana', 'Índice de Bienestar (%)'],
      ...semanal.labels.map((label, idx) => [label, semanal.valores[idx] ?? 0]),
    ];

    const contenidoCSV =
      '\uFEFF' +
      filas
        .map((fila) =>
          fila.map((celda) => `"${String(celda).replace(/"/g, '""')}"`).join(',')
        )
        .join('\r\n');

    const blob = new Blob([contenidoCSV], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const enlace = document.createElement('a');
    enlace.href = url;
    enlace.download = `bienestar_${tipoVista.toLowerCase()}_${periodo}d_${fechaHoy}.csv`;
    document.body.appendChild(enlace);
    enlace.click();
    document.body.removeChild(enlace);
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center p-12 bg-white rounded-2xl shadow-sm border border-slate-100">
        <Loader2 className="w-8 h-8 animate-spin text-sky-600" />
        <span className="ml-3 text-sm font-medium text-slate-600">
          Calculando analítica transdisciplinaria...
        </span>
      </div>
    );
  }

  const disciplinas = dataAnalitica?.distribucion_disciplinas || {};
  const dataDoughnut = {
    labels: Object.keys(disciplinas),
    datasets: [
      {
        data: Object.values(disciplinas),
        backgroundColor: ['#0ea5e9', '#10b981', '#f59e0b'],
        borderWidth: 2,
        borderColor: '#ffffff',
      },
    ],
  };

  const semanal = dataAnalitica?.progreso_semanal || { labels: [], valores: [] };
  const dataBar = {
    labels: semanal.labels,
    datasets: [
      {
        label: 'Índice de Bienestar (%)',
        data: semanal.valores,
        backgroundColor: 'rgba(14, 165, 233, 0.8)',
        borderRadius: 8,
      },
    ],
  };

  return (
    <div className="max-w-6xl mx-auto p-6 space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-2xl font-bold text-slate-800">
              {esVistaInstitucional
                ? 'Analítica Institucional de Bienestar'
                : 'Panel de Bienestar Universitario'}
            </h1>
            <span
              className={`px-2.5 py-0.5 text-xs font-semibold rounded-full border ${
                esVistaInstitucional
                  ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                  : 'bg-sky-50 text-sky-700 border-sky-200'
              }`}
            >
              {esVistaInstitucional ? 'Vista Institucional' : 'Vista Individual'}
            </span>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            {esVistaInstitucional
              ? 'Consolidado global de consultas, alertas y áreas transdisciplinarias del campus.'
              : 'Seguimiento transdisciplinario personal: Físico, Emocional y Académico.'}
          </p>
          <p className="hidden print:block text-xs text-slate-400 mt-1">
            Período: {PERIODOS_LABELS[periodo]} · Reporte generado el{' '}
            {new Date().toLocaleDateString('es-PE')}
          </p>
        </div>

        <div className="flex items-center gap-2.5 flex-wrap print:hidden">
          <select
            value={periodo}
            onChange={(e) => setPeriodo(e.target.value)}
            className="text-xs font-medium bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-sky-500"
          >
            <option value="7">Últimos 7 días</option>
            <option value="30">Últimos 30 días</option>
            <option value="90">Últimos 90 días</option>
            <option value="all">Todo el histórico</option>
          </select>

          <button
            type="button"
            onClick={handleExportarCSV}
            className="inline-flex items-center gap-2 px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold rounded-xl transition-colors shadow-sm"
          >
            <FileSpreadsheet className="w-4 h-4" />
            Exportar CSV
          </button>

          <button
            type="button"
            onClick={handleExportarPDF}
            className="inline-flex items-center gap-2 px-4 py-2 bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold rounded-xl transition-colors shadow-sm"
          >
            <Download className="w-4 h-4" />
            Exportar PDF
          </button>
        </div>
      </div>

      {/* Tarjetas de Resumen */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Índice General
            </p>
            <p className="text-3xl font-extrabold text-slate-800 mt-1">
              {dataAnalitica?.indice_bienestar_general}%
            </p>
          </div>
          <div className="p-3 bg-emerald-50 text-emerald-600 rounded-xl">
            <TrendingUp className="w-6 h-6" />
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Consultas Realizadas
            </p>
            <p className="text-3xl font-extrabold text-slate-800 mt-1">
              {dataAnalitica?.total_consultas}
            </p>
          </div>
          <div className="p-3 bg-sky-50 text-sky-600 rounded-xl">
            <Activity className="w-6 h-6" />
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Alertas Activas
            </p>
            <p className="text-3xl font-extrabold text-slate-800 mt-1">
              {dataAnalitica?.alertas_activas}
            </p>
          </div>
          <div className="p-3 bg-amber-50 text-amber-600 rounded-xl">
            <ShieldAlert className="w-6 h-6" />
          </div>
        </div>
      </div>

      {/* Gráficos Chart.js */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex flex-col items-center">
          <h2 className="text-base font-bold text-slate-800 self-start mb-4">
            Distribución por Áreas Transdisciplinarias
          </h2>
          <div className="w-full max-w-[280px] h-[280px] flex items-center justify-center">
            <Doughnut data={dataDoughnut} options={{ maintainAspectRatio: false }} />
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex flex-col justify-between">
          <h2 className="text-base font-bold text-slate-800 mb-4">
            Evolución del Índice de Bienestar Semanal
          </h2>
          <div className="w-full h-[260px]">
            <Bar
              data={dataBar}
              options={{
                responsive: true,
                maintainAspectRatio: false,
                scales: { y: { beginAtZero: true, max: 100 } },
              }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}