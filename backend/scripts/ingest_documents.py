"""Script CLI para ejecutar el pipeline ETL de documentos autorizados hacia pgvector.

Ejemplos de uso (dentro del contenedor backend):
  python scripts/ingest_documents.py --manifest data/documentos_autorizados/manifest.json
  python scripts/ingest_documents.py --manifest data/documentos_autorizados/manifest.json --dry-run
  python scripts/ingest_documents.py --file data/documentos_autorizados/guia_bienestar_fisico.md \
      --titulo "Guía de Higiene del Sueño y Hábitos Físicos" \
      --fuente "Dirección de Bienestar Universitario" \
      --categoria bienestar_fisico
"""

import argparse
import json
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from dotenv import load_dotenv

load_dotenv(override=False)

from app.services.ai_exceptions import AIServiceError
from app.services.etl_service import ETLService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingesta ETL de documentos autorizados de bienestar universitario hacia pgvector."
    )
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "--manifest",
        type=str,
        help="Ruta al archivo manifest.json con la lista de documentos autorizados.",
    )
    source_group.add_argument(
        "--file",
        type=str,
        help="Ruta a un documento individual (.txt, .md, .pdf o .json).",
    )
    parser.add_argument("--titulo", type=str, help="Título del documento (requerido con --file).")
    parser.add_argument("--fuente", type=str, help="Fuente institucional (requerida con --file).")
    parser.add_argument(
        "--categoria",
        type=str,
        choices=["bienestar_fisico", "bienestar_emocional", "bienestar_academico", "otro"],
        default=None,
        help="Categoría temática del documento.",
    )
    parser.add_argument(
        "--tipo", type=str, default="guia", help="Tipo de documento (guia, manual, protocolo)."
    )
    parser.add_argument("--referencia", type=str, default=None, help="URL o referencia institucional.")
    parser.add_argument(
        "--reprocesar",
        action="store_true",
        help="Reemplaza fragmentos si el documento ya existe con el mismo hash.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Valida extracción y segmentación sin escribir en base de datos ni vectorizar.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    etl = ETLService()

    db = None
    if not args.dry_run:
        from app.db.session import SessionLocal

        db = SessionLocal()

    try:
        if args.manifest:
            summary = etl.ingest_manifest(
                db=db,
                manifest_path=args.manifest,
                reprocesar=args.reprocesar,
                dry_run=args.dry_run,
            )
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 1 if summary["errores"] else 0

        metadata = {
            "titulo": args.titulo or "",
            "fuente": args.fuente or "",
            "categoria": args.categoria,
            "tipo_documento": args.tipo,
            "url_o_referencia": args.referencia,
            "autorizado": True,
        }
        result = etl.ingest_file(
            db=db,
            file_path=args.file,
            metadata=metadata,
            reprocesar=args.reprocesar,
            dry_run=args.dry_run,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except AIServiceError as exc:
        print(json.dumps(exc.to_dict(), ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    finally:
        if db is not None:
            db.close()


if __name__ == "__main__":
    sys.exit(main())