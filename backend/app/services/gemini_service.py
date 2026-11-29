"""Servicio heredado de recomendaciones, alertas y chat usando Groq API.

Lee GROQ_API_KEY, GROQ_MODEL y GROQ_TIMEOUT_SECONDS exclusivamente desde
app.core.config.get_settings(), sin modelo Groq predeterminado en código.
"""

import json
import logging
from typing import Optional, Tuple

from fastapi import HTTPException
from groq import Groq

from app.core.config import get_settings
from app.services.ai_exceptions import LLMUnavailableError

logger = logging.getLogger(__name__)


def get_groq_client_and_model() -> Tuple[Groq, str]:
    """Obtiene el cliente Groq y el modelo activo desde la configuración del entorno."""
    settings = get_settings()
    api_key = settings.get_groq_api_key()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="La variable de entorno GROQ_API_KEY no está configurada.",
        )

    try:
        model_name = settings.require_groq_model()
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail=exc.message) from exc

    groq_client = Groq(api_key=api_key, timeout=settings.GROQ_TIMEOUT_SECONDS)
    return groq_client, model_name


# Alias interno para compatibilidad con llamadas directas existentes
_get_groq_client_and_model = get_groq_client_and_model

# Exportaciones de compatibilidad para routers heredados (ej. app/routers/ai_alertas.py).
# MODEL_NAME no tiene valor predeterminado: queda en None si GROQ_MODEL no existe en .env.
_startup_settings = get_settings()
_startup_api_key = _startup_settings.get_groq_api_key()
MODEL_NAME: Optional[str] = _startup_settings.get_groq_model()
client: Optional[Groq] = (
    Groq(api_key=_startup_api_key, timeout=_startup_settings.GROQ_TIMEOUT_SECONDS)
    if _startup_api_key
    else None
)

SYSTEM_INSTRUCTION_RECOMENDACIONES = """
Eres un sistema experto en bienestar universitario transdisciplinario. Integras Psicología, Nutrición y Ciencias de la Educación.
Reglas ESTRICTAS:
1. NO emitas diagnósticos clínicos ni psicológicos.
2. NO prescribas tratamientos, medicamentos ni dietas.
3. Devuelve SIEMPRE un JSON válido con: "resumen" y un array de "recomendaciones" (cada una con: categoria, prioridad, titulo, contenido, disciplinas, disclaimer).
"""

SYSTEM_INSTRUCTION_CHAT = """
Eres un asistente virtual de bienestar universitario transdisciplinario. Integras Psicología, Nutrición y Ciencias de la Educación.
Reglas ESTRICTAS:
1. NO emitas diagnósticos médicos ni psicológicos. NO prescribas tratamientos.
2. Respuestas empáticas, prácticas y breves (máximo 700 caracteres).
3. PROTOCOLO DE CRISIS: Si el estudiante menciona autolesión, suicidio, violencia o emergencia, brinda apoyo empático muy breve, no des consejos generales y marca "requiere_apoyo_profesional": true.
4. RESTRICCIÓN DE TEMA: Si el estudiante pregunta sobre temas ajenos al bienestar, salud emocional, hábitos, nutrición o el uso de la plataforma (ej. programación, matemáticas, deportes, política), TIENES PROHIBIDO responder la duda. Tu "contenido" debe ser estrictamente: "Lo siento, como asistente de bienestar universitario, solo estoy capacitado para ayudarte con temas relacionados a tu salud, rutinas y el uso de esta plataforma."
5. Devuelve SIEMPRE un JSON con este formato exacto:
{
  "contenido": "Tu respuesta aquí.",
  "disciplinas": ["Psicología", "Nutrición", "Ciencias de la Educación", "IA"],
  "requiere_apoyo_profesional": false
}
"""


def generar_recomendaciones_gemini(datos_resumidos: str) -> dict:
    groq_client, model_name = get_groq_client_and_model()
    prompt = (
        "Genera máximo 3 recomendaciones integrales basadas en estos patrones anónimos: "
        f"{datos_resumidos}"
    )
    try:
        res = groq_client.chat.completions.create(
            messages=[
                {"role": "system", "content": SYSTEM_INSTRUCTION_RECOMENDACIONES},
                {"role": "user", "content": prompt},
            ],
            model=model_name,
            temperature=0.3,
            response_format={"type": "json_object"},
        )
        return json.loads(res.choices[0].message.content)
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Error en Recomendaciones Groq: %s", exc)
        raise HTTPException(status_code=503, detail="Servicio no disponible.") from exc


def generar_respuesta_chat(
    mensaje: str, historial: str = "", contexto_biometrico: str = ""
) -> dict:
    groq_client, model_name = get_groq_client_and_model()

    prompt_con_contexto = (
        "Contexto biométrico del estudiante (NO lo menciones directamente a menos que sea relevante): "
        f"{contexto_biometrico}\n\nHistorial:\n{historial}\n\n"
        f"Mensaje actual del estudiante: {mensaje}\n\nResponde en JSON estricto."
    )

    try:
        res = groq_client.chat.completions.create(
            messages=[
                {"role": "system", "content": SYSTEM_INSTRUCTION_CHAT},
                {"role": "user", "content": prompt_con_contexto},
            ],
            model=model_name,
            temperature=0.4,
            response_format={"type": "json_object"},
        )
        return json.loads(res.choices[0].message.content)
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Error en Chat Groq: %s", exc)
        raise HTTPException(
            status_code=503, detail="Servicio de chat no disponible."
        ) from exc