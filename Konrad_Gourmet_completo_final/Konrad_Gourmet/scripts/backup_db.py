"""Respaldo diario de la base SQLite con retención configurable (RNF-ALM-02).

Uso:  python scripts/backup_db.py [--dir backups] [--keep 7]
Para PostgreSQL en producción use pg_dump programado (cron/servicio del proveedor).
"""
import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.core.config import settings  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default="backups")
    parser.add_argument("--keep", type=int, default=7, help="cantidad de respaldos a conservar")
    args = parser.parse_args()

    if not settings.database_url.startswith("sqlite:///"):
        print("Este script solo respalda SQLite; para PostgreSQL use pg_dump.")
        return 1
    origen = Path(settings.database_url.replace("sqlite:///", "", 1))
    destino_dir = Path(args.dir)
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"{origen.stem}_{datetime.now():%Y%m%d_%H%M%S}.db"

    with sqlite3.connect(origen) as src, sqlite3.connect(destino) as dst:
        src.backup(dst)  # copia consistente aunque la app esté en uso
    print(f"Respaldo creado: {destino}")

    antiguos = sorted(destino_dir.glob(f"{origen.stem}_*.db"))[:-args.keep]
    for viejo in antiguos:
        viejo.unlink()
        print(f"Eliminado por retención: {viejo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
