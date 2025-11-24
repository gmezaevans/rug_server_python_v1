import argparse
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text


def main():
    parser = argparse.ArgumentParser(description="Cuenta registros en vin_desc_matches para un VIN")
    parser.add_argument("--vin", required=True, help="VIN a consultar")
    args = parser.parse_args()

    load_dotenv()
    db_url = os.getenv("DB_URL")
    if not db_url:
        raise RuntimeError("DB_URL no está definido en .env")
    engine = create_engine(db_url)

    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT COUNT(*) AS c FROM vin_desc_matches WHERE vin = :vin"),
                {"vin": args.vin},
            ).fetchone()
            cnt = int(row[0] or 0) if row else 0
            print(cnt)
    except Exception as e:
        print(f"[ERROR] {e}")


if __name__ == "__main__":
    main()