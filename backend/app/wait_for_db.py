"""Attend que PostgreSQL accepte les connexions (démarrage Docker)."""
import os
import sys
import time

from sqlalchemy import create_engine, text


def main() -> int:
    url = os.environ.get("MIGRATION_DATABASE_URL") or os.environ["DATABASE_URL"]
    deadline = time.monotonic() + int(os.environ.get("DB_WAIT_SECONDS", "90"))
    engine = create_engine(url, pool_pre_ping=True)
    while True:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return 0
        except Exception as exc:  # noqa: BLE001
            if time.monotonic() > deadline:
                print(f"Base de données injoignable : {exc.__class__.__name__}", file=sys.stderr)
                return 1
            time.sleep(2)
        finally:
            engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
