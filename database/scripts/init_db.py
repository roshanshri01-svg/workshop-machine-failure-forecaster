"""Initialize the relational database schema without inserting any dummy data."""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import inspect

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Config
from app.db import Base, create_db_engine
import app.models  # noqa: F401  (register all ORM tables with Base.metadata)


def init_database(database_url: str | None = None) -> list[str]:
    """Create all schema tables if they do not exist and return table names."""
    engine = create_db_engine(database_url or Config.SQLALCHEMY_DATABASE_URI)
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    tables = sorted(inspector.get_table_names())
    engine.dispose()
    return tables


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else None
    tables = init_database(url)
    print(f"[OK] Initialized empty relational schema ({len(tables)} tables):")
    for name in tables:
        print(f"  - {name}")
    print("[INFO] Zero records inserted. Run ingest_nasa_ims.py after schema approval.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
