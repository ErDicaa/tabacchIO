"""Importa tabaccherie e distributori automatici reali da OpenStreetMap nelle principali città italiane."""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import Base, SessionLocal, engine
from app.main import _ensure_extra_columns
from app.models import TobacconistMachine
from app.osm import fetch_osm_tobacconists

# (Nome città, min_lat, max_lat, min_lng, max_lng)
ITALIAN_CITIES = [
    ("Roma", 41.84, 41.96, 12.42, 12.56),
    ("Milano", 45.43, 45.51, 9.13, 9.25),
    ("Napoli", 40.82, 40.88, 14.21, 14.31),
    ("Torino", 45.03, 45.10, 7.63, 7.72),
    ("Bologna", 44.47, 44.52, 11.31, 11.38),
    ("Firenze", 43.75, 43.80, 11.22, 11.29),
    ("Palermo", 38.09, 38.15, 13.33, 13.39),
    ("Genova", 44.39, 44.43, 8.90, 8.98),
    ("Bari", 41.10, 41.14, 16.84, 16.90),
    ("Verona", 45.42, 45.46, 10.97, 11.02),
    ("Padova", 45.39, 45.43, 11.85, 11.91),
    ("Catania", 37.49, 37.53, 15.06, 15.11),
]


async def run_import() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_extra_columns()
    db = SessionLocal()
    total_added = 0

    try:
        existing_osm_ids = {
            row[0]
            for row in db.query(TobacconistMachine.osm_id).filter(TobacconistMachine.osm_id.is_not(None)).all()
        }

        for city_name, min_lat, max_lat, min_lng, max_lng in ITALIAN_CITIES:
            items = await fetch_osm_tobacconists(min_lat, max_lat, min_lng, max_lng)
            added_city = 0
            for item in items:
                if item.osm_id in existing_osm_ids:
                    continue

                hours_str = (item.osm_opening_hours or "").strip()
                is_h24 = "24/7" in hours_str
                accepts_card = bool(item.osm_accepts_card or item.osm_accepts_contactless)
                accepts_contactless = bool(item.osm_accepts_contactless)

                machine = TobacconistMachine(
                    osm_id=item.osm_id,
                    name=item.name,
                    address=item.address,
                    city=item.city or city_name,
                    lat=item.lat,
                    lng=item.lng,
                    status="WORKING" if item.osm_has_vending else "UNVERIFIED",
                    accepts_card=accepts_card,
                    accepts_contactless=accepts_contactless,
                    accepts_cash=True,
                    gives_change=None,
                    hours_mode="H24" if is_h24 else "UNKNOWN",
                    reads_health_card=True,
                    reads_cie=False,
                    has_cigarettes=True,
                    phone=item.osm_phone,
                    opening_hours=item.osm_opening_hours,
                    source="OPENSTREETMAP",
                    notes="Importato da OpenStreetMap: conferma lo stato della macchinetta e il pagamento con carta!"
                    if not item.osm_has_vending
                    else "Distributore segnalato su OpenStreetMap: conferma se accetta carta/contactless.",
                    confirmations_count=1 if item.osm_has_vending else 0,
                    last_verified_at=datetime.now(timezone.utc),
                )
                db.add(machine)
                existing_osm_ids.add(item.osm_id)
                added_city += 1
                total_added += 1

            db.commit()
            print(f"{city_name}: trovati {len(items)}, importati {added_city}")
            await asyncio.sleep(0.8)

        total_in_db = db.query(TobacconistMachine).count()
        print(f"COMPLETATO: +{total_added} nuovi tabaccai importati. Totale nel database: {total_in_db}")
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(run_import())
