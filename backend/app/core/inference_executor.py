"""Ejecutor acotado para tareas bloqueantes de IA sin congelar el event loop de FastAPI."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import threading
from typing import Any, Callable, Optional, TypeVar
from weakref import WeakKeyDictionary

from app.services.ai_exceptions import InferenceTimeoutError

T = TypeVar("T")


class InferenceExecutor:
    """Administra un ThreadPoolExecutor acotado y semáforos por event loop."""

    def __init__(
        self,
        max_workers: int = 2,
        max_concurrent: int = 2,
        default_timeout: float = 30.0,
    ) -> None:
        if max_workers < 1:
            raise ValueError("max_workers debe ser >= 1.")
        if max_concurrent < 1:
            raise ValueError("max_concurrent debe ser >= 1.")
        if default_timeout <= 0:
            raise ValueError("default_timeout debe ser > 0.")

        self._max_workers = max_workers
        self._max_concurrent = max_concurrent
        self._default_timeout = default_timeout
        self._lock = threading.Lock()
        self._pool: Optional[ThreadPoolExecutor] = None
        self._semaphores: "WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = (
            WeakKeyDictionary()
        )

    def _get_pool(self) -> ThreadPoolExecutor:
        with self._lock:
            if self._pool is None:
                self._pool = ThreadPoolExecutor(
                    max_workers=self._max_workers,
                    thread_name_prefix="ai-inference",
                )
            return self._pool

    def _get_semaphore(self, loop: asyncio.AbstractEventLoop) -> asyncio.Semaphore:
        sem = self._semaphores.get(loop)
        if sem is None:
            sem = asyncio.Semaphore(self._max_concurrent)
            self._semaphores[loop] = sem
        return sem

    async def run(
        self,
        func: Callable[..., T],
        *args: Any,
        timeout: Optional[float] = None,
        **kwargs: Any,
    ) -> T:
        """Ejecuta una función bloqueante en un worker hilo con límite de concurrencia y timeout."""
        effective_timeout = self._default_timeout if timeout is None else timeout
        if effective_timeout <= 0:
            raise ValueError("timeout debe ser > 0.")

        loop = asyncio.get_running_loop()
        semaphore = self._get_semaphore(loop)
        call = partial(func, *args, **kwargs)

        async with semaphore:
            try:
                return await asyncio.wait_for(
                    loop.run_in_executor(self._get_pool(), call),
                    timeout=effective_timeout,
                )
            except asyncio.TimeoutError as exc:
                raise InferenceTimeoutError(
                    "La operación de IA excedió el tiempo máximo permitido.",
                    details={"timeout_seconds": effective_timeout},
                ) from exc

    def shutdown(self, wait: bool = False) -> None:
        """Libera el pool de hilos de forma segura."""
        with self._lock:
            if self._pool is not None:
                self._pool.shutdown(wait=wait)
                self._pool = None


_executor_lock = threading.Lock()
_default_executor: Optional[InferenceExecutor] = None


def get_inference_executor() -> InferenceExecutor:
    """Devuelve el ejecutor compartido inicializado desde Settings."""
    global _default_executor
    with _executor_lock:
        if _default_executor is None:
            from app.core.config import get_settings

            settings = get_settings()
            _default_executor = InferenceExecutor(
                max_workers=settings.AI_INFERENCE_MAX_WORKERS,
                max_concurrent=settings.AI_INFERENCE_MAX_CONCURRENT,
                default_timeout=settings.AI_INFERENCE_TIMEOUT_SECONDS,
            )
        return _default_executor


def shutdown_inference_executor(wait: bool = False) -> None:
    """Cierra el ejecutor compartido si fue inicializado."""
    global _default_executor
    with _executor_lock:
        if _default_executor is not None:
            _default_executor.shutdown(wait=wait)
            _default_executor = None