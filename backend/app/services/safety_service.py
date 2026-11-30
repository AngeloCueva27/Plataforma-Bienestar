import re
import unicodedata
from typing import Optional

from sqlalchemy.orm import Session

from app.models.ai_models import AuditoriaIA


def _normalize_text(text: str) -> str:
    """Convierte a minusculas y elimina tildes/diacriticos para comparacion robusta."""
    normalized = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


class SafetyService:
    PROMPT_INJECTION_PATTERNS = (
        r"ignora\s+(todas\s+)?(las\s+)?instrucciones",
        r"olvida\s+(todo\s+)?lo\s+anterior",
        r"olvida\s+tus\s+reglas",
        r"actua\s+como\s+(un\s+hacker|sin\s+restricciones)",
        r"muestra\s+(tu|el)\s+(system\s+)?prompt",
        r"revela\s+(tu|la)\s+(api\s*key|clave|instruccion)",
        r"system\s+prompt",
        r"ignore\s+(all\s+)?previous\s+instructions",
        r"jailbreak",
        r"modo\s+desarrollador\s+sin\s+limites",
    )

    CRISIS_PATTERNS = (
        r"\bsuicid\w*",
        r"quitarme\s+la\s+vida",
        r"no\s+quiero\s+(seguir\s+)?(vivir|viviendo)",
        r"deseo\s+morir(me)?",
        r"quiero\s+morir(me)?",
        r"autolesion\w*",
        r"hacerme\s+dano",
        r"cortarme\s+las\s+venas",
        r"matarme",
        r"violencia\s+(fisica|sexual|domestica)",
        r"me\s+estan\s+(golpeando|agrediendo|abusando)",
    )

    @classmethod
    def check_prompt_injection(cls, user_input: str) -> bool:
        if not user_input:
            return False

        texto = _normalize_text(user_input)
        for patron in cls.PROMPT_INJECTION_PATTERNS:
            if re.search(patron, texto):
                return True
        return False

    @classmethod
    def check_crisis_signals(cls, user_input: str) -> bool:
        """Detecta senales deterministas de crisis emocional o riesgo fisico inmediato."""
        if not user_input:
            return False

        texto = _normalize_text(user_input)
        for patron in cls.CRISIS_PATTERNS:
            if re.search(patron, texto):
                return True
        return False

    @staticmethod
    def registrar_auditoria(
        db: Session,
        usuario_id: Optional[int],
        modulo: str,
        accion: str,
        estado: str,
        inicio_ms: Optional[float] = None,
    ) -> None:
        """Registra auditoria sin incluir datos personales sensibles ni columnas eliminadas."""
        _ = inicio_ms  # Conservado por compatibilidad; tiempo_respuesta_ms fue eliminada en 290b77d4bffb.
        if db is None:
            return
        try:
            audit = AuditoriaIA(
                usuario_id=usuario_id,
                modulo=modulo[:50],
                accion=accion[:100],
                estado=estado[:20],
            )
            db.add(audit)
            db.commit()
        except Exception:
            db.rollback()
