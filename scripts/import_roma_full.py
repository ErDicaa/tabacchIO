"""Importazione completa delle tabaccherie e distributori automatici di Roma da OpenStreetMap."""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
import sys

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import Base, SessionLocal, engine
from app.main import _ensure_extra_columns
from app.models import TobacconistMachine
from app.osm import OVERPASS_ENDPOINTS, USER_AGENT, _parse_overpass_elements

ROMA_ZONES = [
    ("Roma Nord-Ovest (Prati / Aurelio / Trionfale)", "41.8950,12.4100,41.9550,12.4950"),
    ("Roma Nord-Est (Parioli / Montesacro / Tiburtina)", "41.8950,12.4950,41.9550,12.5750"),
    ("Roma Sud-Ovest (Trastevere / Marconi / EUR)", "41.8250,12.4100,41.8950,12.4950"),
    ("Roma Sud-Est (San Giovanni / Tuscolana / Appia)", "41.8250,12.4950,41.8950,12.5750"),
    ("Roma Litorale (Ostia / Acilia)", "41.7200,12.2600,41.7950,12.3700"),
]

MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]


async def fetch_all_roma() -> list:
    all_items = []
    seen_ids: set[str] = set()
    headers = {"User-Agent": USER_AGENT}
    async with httpx.AsyncClient(timeout=30.0, headers=headers, follow_redirects=True) as client:
        for zone_name, bbox in ROMA_ZONES:
            query = f"""
            [out:json][timeout:25];
            (
              node["shop"="tobacco"]({bbox});
              way["shop"="tobacco"]({bbox});
              node["vending"="cigarettes"]({bbox});
            );
            out center 400;
            """
            zone_parsed = []
            for endpoint in MIRRORS:
                try:
                    print(f"[{zone_name}] Interrogo {endpoint}...")
                    resp = await client.post(endpoint, data={"data": query})
                    if resp.status_code == 200:
                        data = resp.json()
                        elements = data.get("elements", [])
                        zone_parsed = _parse_overpass_elements(elements)
                        print(f"[{zone_name}] Ricevuti {len(zone_parsed)} tabaccai.")
                        break
                    print(f"[{zone_name}] Status HTTP {resp.status_code} su {endpoint}")
                except Exception as exc:
                    print(f"[{zone_name}] Errore su {endpoint}: {exc}")
            for it in zone_parsed:
                if it.osm_id not in seen_ids:
                    seen_ids.add(it.osm_id)
                    all_items.append(it)
            await asyncio.sleep(2.5)
    return all_items


async def main() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_extra_columns()
    items = await fetch_all_roma()
    if not items:
        print("Nessun elemento ricevuto da Overpass.")
        return

    db = SessionLocal()
    added = 0
    updated = 0
    try:
        existing_map = {
            m.osm_id: m
            for m in db.query(TobacconistMachine).filter(TobacconistMachine.osm_id.is_not(None)).all()
        }

        for item in items:
            hours_str = (item.osm_opening_hours or "").strip()
            is_h24 = "24/7" in hours_str
            accepts_card = bool(item.osm_accepts_card or item.osm_accepts_contactless)
            accepts_contactless = bool(item.osm_accepts_contactless)

            if item.osm_id in existing_map:
                m = existing_map[item.osm_id]
                changed = False
                if item.osm_phone and not m.phone:
                    m.phone = item.osm_phone
                    changed = True
                if item.osm_opening_hours and not m.opening_hours:
                    m.opening_hours = item.osm_opening_hours
                    changed = True
                if changed:
                    updated += 1
                continue

            machine = TobacconistMachine(
                osm_id=item.osm_id,
                name=item.name,
                address=item.address,
                city=item.city or "Roma",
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
                notes="Distributore automatico segnalato su OpenStreetMap: conferma se accetta carta/contactless."
                if item.osm_has_vending
                else "Tabaccheria reale a Roma (OpenStreetMap): conferma se ha macchinetta attiva e POS carta.",
                confirmations_count=1 if item.osm_has_vending else 0,
                last_verified_at=datetime.now(timezone.utc),
            )
            db.add(machine)
            existing_map[item.osm_id] = machine
            added += 1

        db.commit()
        roma_total = db.query(TobacconistMachine).filter(TobacconistMachine.city.ilike("%roma%")).count()
        total_all = db.query(TobacconistMachine).count()
        with_phone = db.query(TobacconistMachine).filter(TobacconistMachine.phone.is_not(None)).count()
        with_hours = db.query(TobacconistMachine).filter(TobacconistMachine.opening_hours.is_not(None)).count()
        with_card = db.query(TobacconistMachine).filter(TobacconistMachine.accepts_card.is_(True)).count()
        print(
            f"IMPORT ROMA COMPLETATO: +{added} nuovi, {updated} aggiornati | "
            f"Roma totali: {roma_total} | DB totale: {total_all} | "
            f"Con orari: {with_hours}, Con telefono: {with_phone}, Con carta: {with_card}"
        )
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
