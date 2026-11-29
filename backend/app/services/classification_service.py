"""Servicio RFDL-01: Clasificación temática no diagnóstica con Transformer preentrenado.

Utiliza un modelo zero-shot NLI configurable por variables de entorno (por defecto
MoritzLaurer/mDeBERTa-v3-base-mnli-xnli), sin entrenar desde cero, aplicando umbrales
provisionales configurables y un mecanismo explícito de respaldo ante fallo o timeout.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any, Callable, Dict, List, Optional

from app.core.inference_executor import InferenceExecutor, get_inference_executor
from app.services.ai_contracts import TemaBienestar
from app.services.ai_exceptions import (
    AIServiceError,
    InferenceTimeoutError,
    ModelLoadError,
    ModelUnavailableError,
)

logger = logging.getLogger(__name__)

AVISO_ALCANCE_NO_DIAGNOSTICO = (
    "Clasificación temática informativa; no constituye diagnóstico clínico ni psicológico."
)

# Etiquetas descriptivas en español para inferencia zero-shot NLI,
# mapeadas de vuelta a las categorías canónicas de RFDL-01.
CATEGORY_DESCRIPTIONS: Dict[TemaBienestar, str] = {
    TemaBienestar.BIENESTAR_FISICO: (
        "bienestar físico, sueño, alimentación, hidratación, actividad física o descanso corporal"
    ),
    TemaBienestar.BIENESTAR_EMOCIONAL: (
        "bienestar emocional, estrés, ansiedad, estado de ánimo o manejo de emociones"
    ),
    TemaBienestar.BIENESTAR_ACADEMICO: (
        "bienestar académico, estudio, concentración, exámenes, organización o carga universitaria"
    ),
    TemaBienestar.OTRO: (
        "otro tema general o consulta ajena al bienestar físico, emocional y académico"
    ),
}

CORE_WELLNESS_CATEGORIES = (
    TemaBienestar.BIENESTAR_FISICO,
    TemaBienestar.BIENESTAR_EMOCIONAL,
    TemaBienestar.BIENESTAR_ACADEMICO,
)


def _resolve_transformers_device(device_setting: str) -> Any:
    """Convierte AI_DEVICE ('cpu', 'cuda', 'mps') al parámetro aceptado por transformers.pipeline."""
    if device_setting == "cuda":
        return 0
    if device_setting == "mps":
        return "mps"
    return -1


def _default_pipeline_loader(
    model_name: str, device_setting: str, hf_home: str
) -> Callable[..., Dict[str, Any]]:
    """Carga el pipeline zero-shot de Hugging Face Transformers de forma controlada."""
    os.environ.setdefault("HF_HOME", hf_home)
    try:
        from transformers import pipeline
    except ImportError as exc:
        raise ModelLoadError(
            "La librería 'transformers' no está instalada en el entorno del servidor."
        ) from exc

    try:
        return pipeline(
            task="zero-shot-classification",
            model=model_name,
            device=_resolve_transformers_device(device_setting),
        )
    except Exception as exc:
        raise ModelLoadError(
            f"No fue posible cargar el modelo clasificador configurado ({model_name})."
        ) from exc


class ClassificationService:
    """Servicio de clasificación temática multi-etiqueta para consultas estudiantiles (RFDL-01)."""

    def __init__(
        self,
        settings: Optional[Any] = None,
        pipeline_loader: Optional[
            Callable[[str, str, str], Callable[..., Dict[str, Any]]]
        ] = None,
        pipeline_fn: Optional[Callable[..., Dict[str, Any]]] = None,
    ) -> None:
        self._settings = settings
        self._pipeline_loader = pipeline_loader or _default_pipeline_loader
        self._pipeline_fn = pipeline_fn
        self._lock = threading.Lock()
        self._description_to_category: Dict[str, TemaBienestar] = {
            desc: cat for cat, desc in CATEGORY_DESCRIPTIONS.items()
        }
        self._candidate_labels: List[str] = list(CATEGORY_DESCRIPTIONS.values())

    def _get_settings(self) -> Any:
        if self._settings is None:
            from app.core.config import get_settings

            self._settings = get_settings()
        return self._settings

    def _get_or_load_pipeline(self) -> Callable[..., Dict[str, Any]]:
        if self._pipeline_fn is not None:
            return self._pipeline_fn

        with self._lock:
            if self._pipeline_fn is None:
                settings = self._get_settings()
                self._pipeline_fn = self._pipeline_loader(
                    settings.AI_CLASSIFIER_MODEL,
                    settings.AI_DEVICE,
                    settings.HF_HOME,
                )
            return self._pipeline_fn

    def preload(self) -> None:
        """Precarga opcional del modelo en memoria (controlada por AI_PRELOAD_MODELS)."""
        self._get_or_load_pipeline()

    def _validate_input_text(self, text: str) -> str:
        if not isinstance(text, str) or not text.strip():
            raise AIServiceError(
                "El texto de la consulta no puede estar vacío.",
                code="INVALID_CLASSIFY_INPUT",
                http_status=422,
            )

        cleaned = text.strip()
        settings = self._get_settings()
        max_chars = int(settings.AI_CLASSIFIER_MAX_INPUT_CHARS)
        if len(cleaned) > max_chars:
            raise AIServiceError(
                f"La consulta excede el límite máximo configurado de {max_chars} caracteres.",
                code="INPUT_TOO_LONG",
                http_status=422,
                details={"max_chars": max_chars, "received_chars": len(cleaned)},
            )
        return cleaned

    def _build_result_from_scores(
        self,
        raw_scores: Dict[TemaBienestar, float],
        *,
        model_name: str,
    ) -> Dict[str, Any]:
        settings = self._get_settings()
        thresholds = settings.classifier_thresholds
        multi_label = bool(settings.AI_CLASSIFIER_MULTI_LABEL)

        normalized_scores: Dict[TemaBienestar, float] = {}
        for cat in TemaBienestar:
            val = float(raw_scores.get(cat, 0.0))
            val = max(0.0, min(1.0, val))
            normalized_scores[cat] = round(val, 4)

        selected_set = set()
        if multi_label:
            for cat in CORE_WELLNESS_CATEGORIES:
                if normalized_scores[cat] >= float(thresholds[cat.value]):
                    selected_set.add(cat)
            if not selected_set:
                selected_set.add(TemaBienestar.OTRO)
        else:
            best_cat = max(TemaBienestar, key=lambda c: normalized_scores[c])
            if normalized_scores[best_cat] >= float(thresholds[best_cat.value]):
                selected_set.add(best_cat)
            else:
                selected_set.add(TemaBienestar.OTRO)

        all_items: List[Dict[str, Any]] = []
        for cat in TemaBienestar:
            all_items.append(
                {
                    "categoria": cat.value,
                    "puntuacion": normalized_scores[cat],
                    "umbral_aplicado": float(thresholds[cat.value]),
                    "seleccionada": cat in selected_set,
                }
            )

        all_items.sort(key=lambda item: item["puntuacion"], reverse=True)
        selected_items = [item for item in all_items if item["seleccionada"]]

        return {
            "estado": "ok",
            "es_diagnostico": False,
            "aviso_alcance": AVISO_ALCANCE_NO_DIAGNOSTICO,
            "categorias_seleccionadas": selected_items,
            "todas_las_puntuaciones": all_items,
            "modelo": model_name,
            "umbrales_provisionales": True,
            "respaldo_activo": False,
            "motivo_respaldo": None,
        }

    def _build_fallback_result(self, reason: str) -> Dict[str, Any]:
        """Respuesta explícita de respaldo cuando el clasificador Transformer falla o excede timeout."""
        settings = self._get_settings()
        thresholds = settings.classifier_thresholds

        all_items: List[Dict[str, Any]] = []
        for cat in TemaBienestar:
            all_items.append(
                {
                    "categoria": cat.value,
                    "puntuacion": 0.0,
                    "umbral_aplicado": float(thresholds[cat.value]),
                    "seleccionada": cat == TemaBienestar.OTRO,
                }
            )

        selected_items = [item for item in all_items if item["seleccionada"]]
        return {
            "estado": "respaldo",
            "es_diagnostico": False,
            "aviso_alcance": AVISO_ALCANCE_NO_DIAGNOSTICO,
            "categorias_seleccionadas": selected_items,
            "todas_las_puntuaciones": all_items,
            "modelo": "respaldo_tematico",
            "umbrales_provisionales": True,
            "respaldo_activo": True,
            "motivo_respaldo": reason,
        }

    def _run_transformer_inference(self, cleaned_text: str) -> Dict[str, Any]:
        settings = self._get_settings()
        clf = self._get_or_load_pipeline()
        try:
            raw_output = clf(
                cleaned_text,
                candidate_labels=self._candidate_labels,
                hypothesis_template=settings.AI_CLASSIFIER_HYPOTHESIS_TEMPLATE,
                multi_label=bool(settings.AI_CLASSIFIER_MULTI_LABEL),
            )
        except AIServiceError:
            raise
        except Exception as exc:
            raise ModelUnavailableError(
                "Ocurrió un fallo durante la inferencia del modelo de clasificación temática."
            ) from exc

        labels = raw_output.get("labels", []) if isinstance(raw_output, dict) else []
        scores = raw_output.get("scores", []) if isinstance(raw_output, dict) else []
        if not labels or len(labels) != len(scores):
            raise ModelUnavailableError(
                "La salida del modelo de clasificación no tiene el formato esperado."
            )

        mapped_scores: Dict[TemaBienestar, float] = {}
        for label, score in zip(labels, scores):
            cat = self._description_to_category.get(label)
            if cat is None:
                try:
                    cat = TemaBienestar(label)
                except ValueError:
                    continue
            mapped_scores[cat] = float(score)

        return self._build_result_from_scores(
            mapped_scores,
            model_name=settings.AI_CLASSIFIER_MODEL,
        )

    def classify(self, text: str, *, allow_fallback: bool = True) -> Dict[str, Any]:
        """Clasificación síncrona; pensada para ejecutarse dentro de un worker hilo."""
        cleaned_text = self._validate_input_text(text)
        try:
            return self._run_transformer_inference(cleaned_text)
        except (ModelLoadError, ModelUnavailableError) as exc:
            if not allow_fallback:
                raise
            logger.warning("Clasificador en modo respaldo: %s", exc.message)
            return self._build_fallback_result(exc.message)

    async def classify_async(
        self,
        text: str,
        *,
        executor: Optional[InferenceExecutor] = None,
        allow_fallback: bool = True,
    ) -> Dict[str, Any]:
        """Ejecuta la clasificación sin bloquear el event loop de FastAPI."""
        cleaned_text = self._validate_input_text(text)
        exec_instance = executor or get_inference_executor()
        try:
            return await exec_instance.run(self._run_transformer_inference, cleaned_text)
        except (ModelLoadError, ModelUnavailableError, InferenceTimeoutError) as exc:
            if not allow_fallback:
                raise
            logger.warning("Clasificador asíncrono en modo respaldo: %s", exc.message)
            return self._build_fallback_result(exc.message)


_service_lock = threading.Lock()
_default_classification_service: Optional[ClassificationService] = None


def get_classification_service() -> ClassificationService:
    """Devuelve la instancia compartida del servicio de clasificación RFDL-01."""
    global _default_classification_service
    with _service_lock:
        if _default_classification_service is None:
            _default_classification_service = ClassificationService()
        return _default_classification_service