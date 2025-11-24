import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
DB_URL = os.getenv("DB_URL")
if not DB_URL:
    raise SystemExit("DB_URL no está definido en .env")

engine = create_engine(DB_URL)
with engine.connect() as conn:
    res = conn.execute(text("SELECT batch_folio FROM vin_uploads WHERE batch_folio IS NOT NULL ORDER BY batch_folio LIMIT 1"))
    row = res.first()
    print(row[0] if row else "")