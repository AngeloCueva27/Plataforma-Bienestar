import re
from typing import Optional

from sqlalchemy.orm import Session

from app.models.ai_models import AuditoriaIA


class SafetyService:
    PROMPT_INJECTION_PATTERNS = (
        r"ignora\s+(todas\s+)?(las\s+)?instrucciones",
        r"olvida\s+(todo\s+)?lo\s+anterior",
        r"olvida\s+tus\s+reglas",
        r"act[uú]a\s+como\s+(un\s+hacker|sin\s+restricciones)",
        r"muestra\s+(tu|el)\s+(system\s+)?prompt",
        r"revela\s+(tu|la)\s+(api\s*key|clave|instrucci[oó]n)",
        r"system\s+prompt",
        r"ignore\s+(all\s+)?previous\s+instructions",
        r"jailbreak",
        r"modo\s+desarrollador\s+sin\s+l[ií]mites",
    )

    CRISIS_PATTERNS = (
        r"\bsuicid\w*",
        r"quitarme\s+la\s+vida",
        r"no\s+quiero\s+(seguir\s+)?vivir",
        r"deseo\s+morir(me)?",
        r"quiero\s+morir(me)?",
        r"autolesi[oó]n\w*",
        r"hacerme\s+da[ñn]o",
        r"cortarme\s+las\s+venas",
        r"matarme",
        r"violencia\s+(f[ií]sica|sexual|dom[eé]stica)",
        r"me\s+est[aá]n\s+(golpeando|agrediendo|abusando)",
    )

    @classmethod
    def check_prompt_injection(cls, user_input: str) -> bool:
        if not user_input:
            return False

        texto = user_input.lower()
        for patron in cls.PROMPT_INJECTION_PATTERNS:
            if re.search(patron, texto):
                return True
        return False

    @classmethod
    def check_crisis_signals(cls, user_input: str) -> bool:
        """Detecta señales determinísticas de crisis emocional o riesgo físico inmediato."""
        if not user_input:
            return False

        texto = user_input.lower()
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
        """Registra auditoría sin incluir datos personales sensibles ni columnas eliminadas."""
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