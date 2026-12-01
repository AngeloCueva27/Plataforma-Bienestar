import api from './api';

export const aiService = {
  /**
   * Envía un mensaje al asistente fundamentado con citas (RFDL-03).
   * @param {string} mensaje
   * @param {object} [opciones]
   * @param {number|null} [opciones.conversacionId]
   * @param {string|null} [opciones.categoria] - Ej: 'bienestar_fisico', 'bienestar_emocional', 'bienestar_academico'
   * @param {number|null} [opciones.limiteFuentes]
   */
  enviarMensajeChat: async (mensaje, opciones = {}) => {
    const payload = { mensaje };
    if (opciones.conversacionId) payload.conversacion_id = opciones.conversacionId;
    if (opciones.categoria) payload.categoria = opciones.categoria;
    if (opciones.limiteFuentes) payload.limite_fuentes = opciones.limiteFuentes;

    const response = await api.post('/api/v1/ai/chat', payload);
    return response.data;
  },

  /**
   * Obtiene el historial persistido (mensajes + fuentes) de una conversación RFDL-03.
   * @param {number} conversacionId
   */
  obtenerHistorialConversacion: async (conversacionId) => {
    const response = await api.get(`/api/v1/ai/chat/${conversacionId}/history`);
    return response.data;
  },

  /**
   * Búsqueda semántica directa sobre documentos autorizados (RFDL-02).
   * @param {string} consulta
   * @param {object} [opciones]
   * @param {number|null} [opciones.limite]
   * @param {string|null} [opciones.categoria]
   */
  buscarConocimiento: async (consulta, opciones = {}) => {
    const payload = { consulta };
    if (opciones.limite) payload.limite = opciones.limite;
    if (opciones.categoria) payload.categoria = opciones.categoria;

    const response = await api.post('/api/v1/ai/search', payload);
    return response.data;
  },

  /**
   * Clasificación temática no diagnóstica (RFDL-01).
   * @param {string} texto
   */
  clasificarConsulta: async (texto) => {
    const response = await api.post('/api/v1/ai/classify', { texto });
    return response.data;
  },

  /**
   * Obtiene el resumen analítico y métricas de bienestar del usuario autenticado.
   */
  obtenerAnaliticaBienestar: async (dias = null) => {
    const params = dias ? { dias } : {};
    const response = await api.get('/api/v1/ai/analytics/summary', { params });
    return response.data;
  },

  /**
   * Limpia el historial previo del usuario.
   */
  limpiarHistorial: async () => {
    const response = await api.delete('/ai/historial');
    return response.data;
  },
};