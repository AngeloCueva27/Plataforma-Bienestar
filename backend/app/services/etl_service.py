"""Pipeline ETL para ingesta de documentos autorizados de bienestar universitario (RFDL-02).

Flujo:
1. Extract: lectura controlada de archivos .txt, .md, .pdf o .json autorizados.
2. Transform: limpieza de texto, normalización Unicode y segmentación con solapamiento configurable.
3. Embed: vectorización en lote mediante EmbeddingService.
4. Load: carga idempotente en PostgreSQL/pgvector (tablas documentos y fragmentos_documento).
"""

from __future__ import annotations

from datetime import date
import hashlib
import json
import logging
from pathlib import Path
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from app.services.ai_contracts import TemaBienestar
from app.services.ai_exceptions import AIServiceError, ETLProcessingError
from app.services.embedding_service import EmbeddingService, get_embedding_service

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf", ".json"}
VALID_CATEGORIES = {cat.value for cat in TemaBienestar}


def compute_sha256(text: str) -> str:
    """Calcula el hash SHA-256 hexadecimal en UTF-8 para trazabilidad y deduplicación."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def clean_document_text(raw_text: str) -> str:
    """Normaliza y limpia texto extraído preservando estructura de párrafos."""
    if not isinstance(raw_text, str):
        raise ETLProcessingError("El contenido extraído no es una cadena de texto válida.")

    text = unicodedata.normalize("NFC", raw_text)
    text = text.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Une palabras partidas por guion al final de línea común en PDFs
    text = re.sub(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ])-\n([a-záéíóúüñ])", r"\1\2", text)

    # Elimina caracteres de control excepto salto de línea y tabulación
    text = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    # Limpia espacios horizontales repetidos por línea
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]

    # Colapsa más de 2 saltos de línea consecutivos en un separador de párrafo
    normalized_lines: List[str] = []
    blank_run = 0
    for line in lines:
        if not line:
            blank_run += 1
            if blank_run <= 1:
                normalized_lines.append("")
        else:
            blank_run = 0
            normalized_lines.append(line)

    return "\n".join(normalized_lines).strip()


def _find_split_point(text: str, start: int, target_end: int, min_chunk_chars: int) -> int:
    """Busca un punto de corte limpio (párrafo, oración o espacio) antes de target_end."""
    if target_end >= len(text):
        return len(text)

    min_break = min(
        target_end, start + max(min_chunk_chars, int((target_end - start) * 0.55))
    )
    window = text[min_break:target_end]

    # 1. Corte preferente por fin de párrafo
    para_idx = window.rfind("\n\n")
    if para_idx != -1:
        return min_break + para_idx

    # 2. Corte por salto de línea
    nl_idx = window.rfind("\n")
    if nl_idx != -1:
        return min_break + nl_idx

    # 3. Corte por fin de oración
    sentence_matches = list(re.finditer(r"[.!?](?:\s|$)", window))
    if sentence_matches:
        return min_break + sentence_matches[-1].end()

    # 4. Corte por espacio para no partir palabras
    space_idx = window.rfind(" ")
    if space_idx != -1:
        return min_break + space_idx

    return target_end


def split_text_into_chunks(
    text: str,
    *,
    chunk_size: int = 380,
    chunk_overlap: int = 60,
    min_chunk_chars: int = 60,
) -> List[Dict[str, Any]]:
    """Divide texto limpio en fragmentos con solapamiento y metadatos de posición."""
    if chunk_overlap >= chunk_size:
        raise ETLProcessingError(
            "chunk_overlap debe ser estrictamente menor que chunk_size."
        )
    if not text or not text.strip():
        return []

    cleaned = text.strip()
    if len(cleaned) <= chunk_size:
        if len(cleaned) < min_chunk_chars:
            logger.info(
                "Documento corto (%s caracteres < mínimo %s); se conserva como único fragmento.",
                len(cleaned),
                min_chunk_chars,
            )
        return [
            {
                "indice_fragmento": 0,
                "texto": cleaned,
                "hash_fragmento": compute_sha256(cleaned),
                "metadatos": {
                    "char_inicio": 0,
                    "char_fin": len(cleaned),
                    "longitud_caracteres": len(cleaned),
                },
            }
        ]

    raw_spans: List[Tuple[int, int, str]] = []
    start = 0
    total_len = len(cleaned)

    while start < total_len:
        target_end = min(total_len, start + chunk_size)
        end = _find_split_point(cleaned, start, target_end, min_chunk_chars)
        if end <= start:
            end = target_end

        segment = cleaned[start:end].strip()
        if segment:
            raw_spans.append((start, end, segment))

        if end >= total_len:
            break

        next_start = max(end - chunk_overlap, start + 1)
        if next_start > 0 and next_start < total_len and not cleaned[next_start - 1].isspace():
            next_space = cleaned.find(" ", next_start)
            if next_space != -1 and next_space < end:
                next_start = next_space + 1
        while next_start < total_len and cleaned[next_start].isspace():
            next_start += 1
        start = next_start

    # Fusiona el último fragmento si quedó por debajo del mínimo configurado
    if len(raw_spans) >= 2 and len(raw_spans[-1][2]) < min_chunk_chars:
        prev_start, _, prev_text = raw_spans[-2]
        _, last_end, last_text = raw_spans[-1]
        if last_text not in prev_text:
            merged = f"{prev_text}\n{last_text}".strip()
            raw_spans[-2] = (prev_start, last_end, merged)
        raw_spans.pop()

    chunks: List[Dict[str, Any]] = []
    for idx, (c_start, c_end, seg_text) in enumerate(raw_spans):
        chunks.append(
            {
                "indice_fragmento": idx,
                "texto": seg_text,
                "hash_fragmento": compute_sha256(seg_text),
                "metadatos": {
                    "char_inicio": c_start,
                    "char_fin": c_end,
                    "longitud_caracteres": len(seg_text),
                },
            }
        )
    return chunks


def extract_text_from_file(file_path: str) -> Tuple[str, Dict[str, Any]]:
    """Extrae texto y metadatos básicos desde archivos .txt, .md, .pdf o .json."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise ETLProcessingError(
            f"El archivo no existe o no es accesible: {file_path}",
            details={"file_path": str(file_path)},
        )

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ETLProcessingError(
            f"Extensión de archivo no soportada: '{ext}'. Soportadas: {sorted(SUPPORTED_EXTENSIONS)}.",
            details={"extension": ext},
        )

    extracted_meta: Dict[str, Any] = {
        "archivo_origen": path.name,
        "extension": ext,
    }

    if ext in {".txt", ".md"}:
        try:
            raw_text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw_text = path.read_text(encoding="latin-1")
        return raw_text, extracted_meta

    if ext == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ETLProcessingError(f"JSON inválido en {path.name}: {exc}") from exc

        if isinstance(data, dict):
            raw_text = data.get("contenido") or data.get("texto") or ""
            if not isinstance(raw_text, str) or not raw_text.strip():
                raise ETLProcessingError(
                    f"El archivo JSON {path.name} debe contener un campo 'contenido' o 'texto' no vacío."
                )
            for key in (
                "titulo",
                "fuente",
                "tipo_documento",
                "categoria",
                "url_o_referencia",
                "autorizado",
                "licencia",
                "fecha_documento",
                "es_demostracion",
                "aviso_demostracion",
            ):
                if key in data and data[key] is not None:
                    extracted_meta[key] = data[key]
            return raw_text, extracted_meta
        raise ETLProcessingError(
            f"El archivo JSON {path.name} debe tener un objeto raíz con el contenido del documento."
        )

    # ext == ".pdf"
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ETLProcessingError(
            "La librería 'pypdf' no está instalada para procesar archivos PDF."
        ) from exc

    try:
        reader = PdfReader(str(path))
        pages_text: List[str] = []
        for page in reader.pages:
            page_content = page.extract_text() or ""
            if page_content.strip():
                pages_text.append(page_content)
        extracted_meta["total_paginas"] = len(reader.pages)
        return "\n\n".join(pages_text), extracted_meta
    except Exception as exc:
        raise ETLProcessingError(f"Error al extraer texto del PDF {path.name}: {exc}") from exc


class ETLService:
    """Pipeline ETL idempotente para cargar documentos autorizados en pgvector."""

    def __init__(
        self,
        settings: Optional[Any] = None,
        embedding_service: Optional[EmbeddingService] = None,
    ) -> None:
        self._settings = settings
        self._embedding_service = embedding_service

    def _get_settings(self) -> Any:
        if self._settings is None:
            from app.core.config import get_settings

            self._settings = get_settings()
        return self._settings

    def _get_embedding_service(self) -> EmbeddingService:
        if self._embedding_service is None:
            self._embedding_service = get_embedding_service()
        return self._embedding_service

    def _validate_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(metadata, dict):
            raise ETLProcessingError("Los metadatos del documento deben ser un diccionario.")

        autorizado = bool(metadata.get("autorizado", True))
        if not autorizado:
            raise ETLProcessingError(
                "Solo se permite ingerir documentos explícitamente autorizados (autorizado=True).",
                details={"autorizado": False},
            )

        titulo = str(metadata.get("titulo", "")).strip()
        fuente = str(metadata.get("fuente", "")).strip()
        if not titulo:
            raise ETLProcessingError("El campo obligatorio 'titulo' no puede estar vacío.")
        if not fuente:
            raise ETLProcessingError("El campo obligatorio 'fuente' no puede estar vacío.")

        categoria_raw = metadata.get("categoria")
        categoria: Optional[str] = None
        if categoria_raw is not None and str(categoria_raw).strip():
            categoria = str(categoria_raw).strip().lower()
            if categoria not in VALID_CATEGORIES:
                raise ETLProcessingError(
                    f"Categoría inválida '{categoria}'. Válidas: {sorted(VALID_CATEGORIES)}.",
                    details={"categoria": categoria},
                )

        tipo_documento = str(metadata.get("tipo_documento", "guia")).strip() or "guia"
        url_o_referencia = metadata.get("url_o_referencia")
        if url_o_referencia is not None:
            url_o_referencia = str(url_o_referencia).strip() or None

        licencia_raw = metadata.get("licencia")
        licencia: Optional[str] = None
        if licencia_raw is not None and str(licencia_raw).strip():
            licencia = str(licencia_raw).strip()[:150]

        fecha_raw = metadata.get("fecha_documento")
        fecha_documento: Optional[date] = None
        if isinstance(fecha_raw, date):
            fecha_documento = fecha_raw
        elif fecha_raw is not None and str(fecha_raw).strip():
            try:
                fecha_documento = date.fromisoformat(str(fecha_raw).strip())
            except ValueError as exc:
                raise ETLProcessingError(
                    f"Formato inválido para 'fecha_documento': '{fecha_raw}'. Use YYYY-MM-DD."
                ) from exc

        es_demostracion = bool(metadata.get("es_demostracion", False))

        extra_meta = metadata.get("metadatos")
        if extra_meta is not None and not isinstance(extra_meta, dict):
            raise ETLProcessingError(
                "El campo 'metadatos' debe ser un diccionario JSON serializable."
            )
        doc_extra_meta = dict(extra_meta) if extra_meta else {}

        aviso_demo = metadata.get("aviso_demostracion")
        if aviso_demo is not None and str(aviso_demo).strip():
            doc_extra_meta["aviso_demostracion"] = str(aviso_demo).strip()

        return {
            "titulo": titulo[:255],
            "fuente": fuente[:255],
            "tipo_documento": tipo_documento[:50],
            "categoria": categoria,
            "url_o_referencia": url_o_referencia[:500] if url_o_referencia else None,
            "autorizado": True,
            "activo": bool(metadata.get("activo", True)),
            "licencia": licencia,
            "fecha_documento": fecha_documento,
            "es_demostracion": es_demostracion,
            "metadatos": doc_extra_meta,
        }

    def prepare_chunks(self, raw_text: str) -> Tuple[str, str, List[Dict[str, Any]]]:
        """Ejecuta limpieza, hash y segmentación sin tocar la base de datos."""
        settings = self._get_settings()
        cleaned = clean_document_text(raw_text)
        if not cleaned:
            raise ETLProcessingError(
                "El documento no contiene texto utilizable tras la limpieza."
            )

        doc_hash = compute_sha256(cleaned)
        chunks = split_text_into_chunks(
            cleaned,
            chunk_size=int(settings.AI_ETL_CHUNK_SIZE),
            chunk_overlap=int(settings.AI_ETL_CHUNK_OVERLAP),
            min_chunk_chars=int(settings.AI_ETL_MIN_CHUNK_CHARS),
        )
        if not chunks:
            raise ETLProcessingError(
                "No fue posible generar fragmentos válidos para el documento."
            )

        return cleaned, doc_hash, chunks

    def ingest_text(
        self,
        db: Any,
        raw_text: str,
        metadata: Dict[str, Any],
        *,
        reprocesar: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Transforma, vectoriza y persiste un documento autorizado en PostgreSQL/pgvector."""
        validated_meta = self._validate_metadata(metadata)
        _, doc_hash, chunks = self.prepare_chunks(raw_text)

        if dry_run:
            return {
                "estado": "dry_run",
                "documento_id": None,
                "titulo": validated_meta["titulo"],
                "fuente": validated_meta["fuente"],
                "categoria": validated_meta["categoria"],
                "es_demostracion": validated_meta["es_demostracion"],
                "hash_contenido": doc_hash,
                "fragmentos_detectados": len(chunks),
                "fragmentos_creados": 0,
            }

        if db is None:
            raise ETLProcessingError(
                "Se requiere una sesión de base de datos activa para cargar documentos."
            )

        from app.models.ai_models import Documento, FragmentoDocumento

        existing_doc = (
            db.query(Documento)
            .filter(Documento.hash_contenido == doc_hash)
            .first()
        )

        if existing_doc is not None and not reprocesar:
            existing_count = (
                db.query(FragmentoDocumento)
                .filter(FragmentoDocumento.documento_id == existing_doc.id)
                .count()
            )
            return {
                "estado": "duplicado_omitido",
                "documento_id": existing_doc.id,
                "titulo": existing_doc.titulo,
                "fuente": existing_doc.fuente,
                "categoria": existing_doc.categoria,
                "es_demostracion": bool(existing_doc.es_demostracion),
                "hash_contenido": doc_hash,
                "fragmentos_detectados": len(chunks),
                "fragmentos_creados": 0,
                "fragmentos_existentes": existing_count,
            }

        embedder = self._get_embedding_service()
        chunk_texts = [c["texto"] for c in chunks]
        embeddings = embedder.embed_documents(chunk_texts)

        try:
            if existing_doc is not None and reprocesar:
                doc_obj = existing_doc
                doc_obj.titulo = validated_meta["titulo"]
                doc_obj.fuente = validated_meta["fuente"]
                doc_obj.tipo_documento = validated_meta["tipo_documento"]
                doc_obj.categoria = validated_meta["categoria"]
                doc_obj.url_o_referencia = validated_meta["url_o_referencia"]
                doc_obj.autorizado = validated_meta["autorizado"]
                doc_obj.activo = validated_meta["activo"]
                doc_obj.licencia = validated_meta["licencia"]
                doc_obj.fecha_documento = validated_meta["fecha_documento"]
                doc_obj.es_demostracion = validated_meta["es_demostracion"]
                doc_obj.metadatos = validated_meta["metadatos"]

                db.query(FragmentoDocumento).filter(
                    FragmentoDocumento.documento_id == doc_obj.id
                ).delete(synchronize_session=False)
                db.flush()
                estado_final = "actualizado"
            else:
                doc_obj = Documento(
                    titulo=validated_meta["titulo"],
                    fuente=validated_meta["fuente"],
                    tipo_documento=validated_meta["tipo_documento"],
                    categoria=validated_meta["categoria"],
                    url_o_referencia=validated_meta["url_o_referencia"],
                    hash_contenido=doc_hash,
                    autorizado=validated_meta["autorizado"],
                    activo=validated_meta["activo"],
                    licencia=validated_meta["licencia"],
                    fecha_documento=validated_meta["fecha_documento"],
                    es_demostracion=validated_meta["es_demostracion"],
                    metadatos=validated_meta["metadatos"],
                )
                db.add(doc_obj)
                db.flush()
                estado_final = "creado"

            fragment_models: List[Any] = []
            for chunk, vector in zip(chunks, embeddings):
                frag_meta = {
                    **chunk["metadatos"],
                    "titulo_documento": doc_obj.titulo,
                    "fuente": doc_obj.fuente,
                    "categoria": doc_obj.categoria,
                    "es_demostracion": bool(doc_obj.es_demostracion),
                }
                fragment_models.append(
                    FragmentoDocumento(
                        documento_id=doc_obj.id,
                        indice_fragmento=chunk["indice_fragmento"],
                        texto=chunk["texto"],
                        hash_fragmento=chunk["hash_fragmento"],
                        metadatos=frag_meta,
                        embedding=vector,
                    )
                )

            db.add_all(fragment_models)
            db.commit()
            db.refresh(doc_obj)

            return {
                "estado": estado_final,
                "documento_id": doc_obj.id,
                "titulo": doc_obj.titulo,
                "fuente": doc_obj.fuente,
                "categoria": doc_obj.categoria,
                "es_demostracion": bool(doc_obj.es_demostracion),
                "hash_contenido": doc_hash,
                "fragmentos_detectados": len(chunks),
                "fragmentos_creados": len(fragment_models),
            }
        except AIServiceError:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            raise ETLProcessingError(
                f"Error al persistir el documento y sus fragmentos en base de datos: {exc}"
            ) from exc

    def ingest_file(
        self,
        db: Any,
        file_path: str,
        metadata: Dict[str, Any],
        *,
        reprocesar: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Extrae, limpia, segmenta, vectoriza y carga un archivo autorizado."""
        raw_text, extracted_meta = extract_text_from_file(file_path)

        merged_meta: Dict[str, Any] = {}
        for key in (
            "titulo",
            "fuente",
            "tipo_documento",
            "categoria",
            "url_o_referencia",
            "autorizado",
            "licencia",
            "fecha_documento",
            "es_demostracion",
            "aviso_demostracion",
        ):
            if key in extracted_meta:
                merged_meta[key] = extracted_meta[key]
        merged_meta.update(metadata or {})

        extra_meta = dict(merged_meta.get("metadatos") or {})
        extra_meta.setdefault("archivo_origen", extracted_meta.get("archivo_origen"))
        extra_meta.setdefault("extension", extracted_meta.get("extension"))
        if "total_paginas" in extracted_meta:
            extra_meta["total_paginas"] = extracted_meta["total_paginas"]
        merged_meta["metadatos"] = extra_meta

        return self.ingest_text(
            db=db,
            raw_text=raw_text,
            metadata=merged_meta,
            reprocesar=reprocesar,
            dry_run=dry_run,
        )

    def ingest_manifest(
        self,
        db: Any,
        manifest_path: str,
        *,
        reprocesar: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Procesa un lote de documentos descritos en un archivo JSON de manifiesto."""
        m_path = Path(manifest_path)
        if not m_path.exists() or not m_path.is_file():
            raise ETLProcessingError(f"Manifiesto no encontrado: {manifest_path}")

        try:
            entries = json.loads(m_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ETLProcessingError(f"No se pudo leer el manifiesto JSON: {exc}") from exc

        if not isinstance(entries, list):
            raise ETLProcessingError("El manifiesto debe ser una lista JSON de documentos.")

        resultados: List[Dict[str, Any]] = []
        errores: List[Dict[str, Any]] = []

        for idx, entry in enumerate(entries):
            if not isinstance(entry, dict) or not entry.get("archivo"):
                errores.append({"indice": idx, "error": "Entrada sin campo 'archivo'."})
                continue

            doc_file = Path(entry["archivo"])
            if not doc_file.is_absolute():
                doc_file = m_path.parent / doc_file

            meta = {k: v for k, v in entry.items() if k != "archivo"}
            try:
                res = self.ingest_file(
                    db=db,
                    file_path=str(doc_file),
                    metadata=meta,
                    reprocesar=reprocesar,
                    dry_run=dry_run,
                )
                resultados.append(res)
            except AIServiceError as exc:
                errores.append(
                    {
                        "indice": idx,
                        "archivo": str(entry.get("archivo")),
                        "code": exc.code,
                        "error": exc.message,
                    }
                )

        return {
            "total_entradas": len(entries),
            "procesados": len(resultados),
            "errores": errores,
            "resultados": resultados,
        }


def get_etl_service() -> ETLService:
    """Crea una instancia del servicio ETL con configuración y embeddings compartidos."""
    return ETLService()