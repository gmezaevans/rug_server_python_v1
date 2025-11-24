import os
import sys
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
DB_URL = os.getenv("DB_URL")
if not DB_URL:
    raise SystemExit("DB_URL no está definido en .env")

if len(sys.argv) < 2:
    raise SystemExit("Uso: python scripts/count_matches_for_batch.py <batch_folio>")

batch = sys.argv[1]
engine = create_engine(DB_URL)
with engine.connect() as conn:
    count = conn.execute(text("SELECT COUNT(*) FROM vin_desc_matches WHERE batch_folio = :b"), {"b": batch}).scalar()
    print(count or 0)