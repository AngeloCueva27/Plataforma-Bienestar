"""Excepciones de dominio estructuradas para los módulos de IA (RFDL-01 a RFDL-03)."""

from typing import Any, Dict, Optional


class AIServiceError(Exception):
    """Excepción base con código, mensaje seguro y código HTTP sugerido."""

    default_code: str = "AI_SERVICE_ERROR"
    default_status: int = 500

    def __init__(
        self,
        message: str,
        *,
        code: Optional[str] = None,
        http_status: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.http_status = http_status or self.default_status
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "status": "error",
            "code": self.code,
            "message": self.message,
        }
        if self.details:
            payload["details"] = self.details
        return payload


class ModelLoadError(AIServiceError):
    default_code = "MODEL_LOAD_ERROR"
    default_status = 503


class ModelUnavailableError(AIServiceError):
    default_code = "MODEL_UNAVAILABLE"
    default_status = 503


class InferenceTimeoutError(AIServiceError):
    default_code = "INFERENCE_TIMEOUT"
    default_status = 504


class LLMUnavailableError(AIServiceError):
    default_code = "LLM_UNAVAILABLE"
    default_status = 503


class LLMInvalidOutputError(AIServiceError):
    default_code = "LLM_INVALID_OUTPUT"
    default_status = 502


class InsufficientEvidenceError(AIServiceError):
    default_code = "INSUFFICIENT_EVIDENCE"
    default_status = 200


class PromptInjectionDetectedError(AIServiceError):
    default_code = "PROMPT_INJECTION_DETECTED"
    default_status = 400


class ETLProcessingError(AIServiceError):
    default_code = "ETL_PROCESSING_ERROR"
    default_status = 422