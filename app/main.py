from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, or_, text
from sqlalchemy.orm import Session, selectinload

from app.antispam import assert_honeypot_empty, get_reporter_hash, rate_limiter
from app.database import Base, SessionLocal, engine, get_db
from app.google_places import get_google_api_key, search_google_places_tobacconists
from app.models import StatusReport, TobacconistMachine
from app.osm import (
    estimate_ip_location,
    fetch_osm_tobacconists,
    geocode_and_snap_address,
    geocode_italy,
    reverse_geocode_italy,
    snap_to_road,
)

load_dotenv()
from app.schemas import (
    MachineCreate,
    MachineDetailOut,
    MachineOut,
    MachineUpdate,
    OsmTobacconistOut,
    ReportCreate,
)
from app.seed import seed_if_empty

STATIC_DIR = Path(__file__).parent / "static"


def _ensure_extra_columns() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("tobacconist_machines"):
        return
    existing = {col["name"] for col in inspector.get_columns("tobacconist_machines")}
    additions = [
        ("phone", "VARCHAR(64)"),
        ("opening_hours", "VARCHAR(240)"),
        ("source", "VARCHAR(32) NOT NULL DEFAULT 'COMMUNITY'"),
        ("google_rating", "FLOAT"),
        ("google_place_id", "VARCHAR(128)"),
    ]
    with engine.begin() as conn:
        for col_name, col_def in additions:
            if col_name not in existing:
                conn.execute(text(f"ALTER TABLE tobacconist_machines ADD COLUMN {col_name} {col_def}"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_extra_columns()
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="tabacchIO API",
    version="0.1.0",
    description="API per tabacchIO: mappa collaborativa dei distributori automatici di tabaccai in Italia.",
    lifespan=lifespan,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "app": "tabacchIO"}


@app.get("/api/machines", response_model=list[MachineOut])
def list_machines(
    min_lat: float | None = Query(default=None),
    max_lat: float | None = Query(default=None),
    min_lng: float | None = Query(default=None),
    max_lng: float | None = Query(default=None),
    accepts_card: bool | None = Query(default=None),
    accepts_contactless: bool | None = Query(default=None),
    gives_change: bool | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    hours_mode: str | None = Query(default=None),
    has_iqos_terea: bool | None = Query(default=None),
    has_vape: bool | None = Query(default=None),
    has_rolling_tobacco: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
) -> list[TobacconistMachine]:
    query = db.query(TobacconistMachine)

    if min_lat is not None and max_lat is not None:
        query = query.filter(TobacconistMachine.lat >= min_lat, TobacconistMachine.lat <= max_lat)
    if min_lng is not None and max_lng is not None:
        query = query.filter(TobacconistMachine.lng >= min_lng, TobacconistMachine.lng <= max_lng)
    if accepts_card is True:
        query = query.filter(TobacconistMachine.accepts_card.is_(True))
    if accepts_contactless is True:
        query = query.filter(TobacconistMachine.accepts_contactless.is_(True))
    if gives_change is True:
        query = query.filter(TobacconistMachine.gives_change.is_(True))
    if status_filter:
        query = query.filter(TobacconistMachine.status == status_filter)
    if hours_mode:
        query = query.filter(TobacconistMachine.hours_mode == hours_mode)
    if has_iqos_terea is True:
        query = query.filter(TobacconistMachine.has_iqos_terea.is_(True))
    if has_vape is True:
        query = query.filter(TobacconistMachine.has_vape.is_(True))
    if has_rolling_tobacco is True:
        query = query.filter(TobacconistMachine.has_rolling_tobacco.is_(True))
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                TobacconistMachine.name.ilike(term),
                TobacconistMachine.address.ilike(term),
                TobacconistMachine.city.ilike(term),
            )
        )

    return query.order_by(TobacconistMachine.last_verified_at.desc()).limit(1000).all()


@app.get("/api/machines/{machine_id}", response_model=MachineDetailOut)
def get_machine(machine_id: str, db: Session = Depends(get_db)) -> TobacconistMachine:
    machine = (
        db.query(TobacconistMachine)
        .options(selectinload(TobacconistMachine.reports))
        .filter(TobacconistMachine.id == machine_id)
        .first()
    )
    if not machine:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Macchinetta non trovata.")
    return machine


@app.post("/api/machines", response_model=MachineDetailOut, status_code=status.HTTP_201_CREATED)
def create_machine(
    payload: MachineCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> TobacconistMachine:
    assert_honeypot_empty(payload.website)
    reporter_hash = get_reporter_hash(request)
    rate_limiter.check(
        key=f"create:{reporter_hash}",
        max_requests=12,
        window_seconds=3600,
        detail="Hai inviato troppe segnalazioni in poco tempo. Riprova tra qualche minuto.",
    )

    # Se esiste già una macchinetta associata allo stesso osm_id, la aggiorniamo invece di duplicarla
    if payload.osm_id:
        existing = db.query(TobacconistMachine).filter(TobacconistMachine.osm_id == payload.osm_id).first()
        if existing:
            data = payload.model_dump(exclude={"website", "osm_id"})
            for field, val in data.items():
                setattr(existing, field, val)
            existing.confirmations_count += 1
            existing.last_verified_at = datetime.now(timezone.utc)
            db.add(
                StatusReport(
                    machine_id=existing.id,
                    report_type="EDIT",
                    comment="Dati aggiornati dalla community",
                    reporter_hash=reporter_hash,
                )
            )
            db.commit()
            db.refresh(existing)
            return existing

    data = payload.model_dump(exclude={"website"})
    if data.get("accepts_contactless"):
        data["accepts_card"] = True

    machine = TobacconistMachine(
        **data,
        confirmations_count=1,
        last_verified_at=datetime.now(timezone.utc),
    )
    db.add(machine)
    db.flush()

    db.add(
        StatusReport(
            machine_id=machine.id,
            report_type="CONFIRM" if machine.status == "WORKING" else machine.status,
            comment="Prima segnalazione su tabacchIO",
            reporter_hash=reporter_hash,
        )
    )
    db.commit()
    db.refresh(machine)
    return machine


@app.patch("/api/machines/{machine_id}", response_model=MachineDetailOut)
def update_machine(
    machine_id: str,
    payload: MachineUpdate,
    request: Request,
    db: Session = Depends(get_db),
) -> TobacconistMachine:
    assert_honeypot_empty(payload.website)
    reporter_hash = get_reporter_hash(request)
    rate_limiter.check(
        key=f"edit:{reporter_hash}:{machine_id}",
        max_requests=4,
        window_seconds=600,
        detail="Hai già modificato questa macchinetta di recente. Attendi qualche minuto.",
    )

    machine = (
        db.query(TobacconistMachine)
        .options(selectinload(TobacconistMachine.reports))
        .filter(TobacconistMachine.id == machine_id)
        .first()
    )
    if not machine:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Macchinetta non trovata.")

    updates = payload.model_dump(exclude_unset=True, exclude={"website"})
    if updates.get("accepts_contactless") is True:
        updates["accepts_card"] = True

    for field, val in updates.items():
        setattr(machine, field, val)

    machine.last_verified_at = datetime.now(timezone.utc)
    db.add(
        StatusReport(
            machine_id=machine.id,
            report_type="EDIT",
            comment="Scheda aggiornata",
            reporter_hash=reporter_hash,
        )
    )
    db.commit()
    db.refresh(machine)
    return machine


@app.post("/api/machines/{machine_id}/report", response_model=MachineDetailOut)
def report_machine_status(
    machine_id: str,
    payload: ReportCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> TobacconistMachine:
    assert_honeypot_empty(payload.website)
    reporter_hash = get_reporter_hash(request)
    rate_limiter.check(
        key=f"report:{reporter_hash}:{machine_id}",
        max_requests=2,
        window_seconds=600,
        detail="Hai già inviato una verifica per questa macchinetta negli ultimi minuti.",
    )

    machine = (
        db.query(TobacconistMachine)
        .options(selectinload(TobacconistMachine.reports))
        .filter(TobacconistMachine.id == machine_id)
        .first()
    )
    if not machine:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Macchinetta non trovata.")

    now = datetime.now(timezone.utc)
    if payload.report_type == "CONFIRM":
        machine.confirmations_count += 1
        if machine.status == "UNVERIFIED":
            machine.status = "WORKING"
    elif payload.report_type == "WORKING":
        machine.status = "WORKING"
        machine.confirmations_count += 1
    elif payload.report_type == "POS_DOWN":
        machine.status = "POS_DOWN"
    elif payload.report_type == "OUT_OF_ORDER":
        machine.status = "OUT_OF_ORDER"

    machine.last_verified_at = now
    db.add(
        StatusReport(
            machine_id=machine.id,
            report_type=payload.report_type,
            comment=payload.comment,
            reporter_hash=reporter_hash,
            created_at=now,
        )
    )
    db.commit()
    db.refresh(machine)
    return machine


@app.get("/api/osm/nearby", response_model=list[OsmTobacconistOut])
async def get_osm_nearby(
    min_lat: float = Query(..., ge=35.0, le=47.5),
    max_lat: float = Query(..., ge=35.0, le=47.5),
    min_lng: float = Query(..., ge=6.0, le=19.0),
    max_lng: float = Query(..., ge=6.0, le=19.0),
    db: Session = Depends(get_db),
) -> list[OsmTobacconistOut]:
    if min_lat >= max_lat or min_lng >= max_lng:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bounding box non valida.")

    osm_items = await fetch_osm_tobacconists(min_lat, max_lat, min_lng, max_lng)
    if not osm_items:
        return []

    osm_ids = [item.osm_id for item in osm_items]
    claimed = {
        row[0]
        for row in db.query(TobacconistMachine.osm_id)
        .filter(TobacconistMachine.osm_id.in_(osm_ids))
        .all()
        if row[0]
    }
    return [item for item in osm_items if item.osm_id not in claimed]


@app.get("/api/geocode")
async def geocode(q: str = Query(..., min_length=2, max_length=120)) -> list[dict]:
    return await geocode_italy(q.strip())


@app.get("/api/reverse-geocode")
async def reverse_geocode(
    lat: float = Query(..., ge=35.0, le=47.5),
    lng: float = Query(..., ge=6.0, le=19.0),
) -> dict:
    return await reverse_geocode_italy(lat, lng)


@app.get("/api/snap-address")
async def snap_address(
    address: str = Query(..., min_length=3, max_length=240),
    city: str | None = Query(default=None, max_length=100),
) -> dict:
    result = await geocode_and_snap_address(address.strip(), city.strip() if city else None)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Indirizzo non trovato. Prova a includere via, numero civico e città.",
        )
    return result


@app.get("/api/snap-point")
async def snap_point(
    lat: float = Query(..., ge=35.0, le=47.5),
    lng: float = Query(..., ge=6.0, le=19.0),
) -> dict:
    snapped_lat, snapped_lng, road_name = await snap_to_road(lat, lng)
    return {
        "lat": snapped_lat,
        "lng": snapped_lng,
        "road_name": road_name,
        "street_view_url": f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={snapped_lat:.6f},{snapped_lng:.6f}",
    }


@app.get("/api/ip-location")
async def ip_location() -> dict:
    loc = await estimate_ip_location()
    if not loc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Posizione IP non disponibile.")
    return loc


@app.post("/api/google/import")
async def import_from_google_places(
    lat: float = Query(..., ge=35.0, le=47.5),
    lng: float = Query(..., ge=6.0, le=19.0),
    radius_m: float = Query(default=2500.0, ge=500.0, le=10000.0),
    db: Session = Depends(get_db),
) -> dict:
    if not get_google_api_key():
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Configura GOOGLE_PLACES_API_KEY nel file .env per importare dati da Google Maps Places API.",
        )

    places = await search_google_places_tobacconists(lat, lng, radius_m=radius_m)
    imported = 0
    for item in places:
        gid = item.get("google_place_id")
        if gid and db.query(TobacconistMachine).filter(TobacconistMachine.google_place_id == gid).first():
            continue
        machine = TobacconistMachine(
            google_place_id=gid,
            name=item["name"],
            address=item["address"],
            lat=item["lat"],
            lng=item["lng"],
            status="UNVERIFIED",
            accepts_card=item["accepts_card"],
            accepts_contactless=item["accepts_contactless"],
            accepts_cash=True,
            hours_mode="UNKNOWN",
            phone=item["phone"],
            opening_hours=item["opening_hours"],
            google_rating=item["google_rating"],
            source="GOOGLE_PLACES",
            confirmations_count=0,
        )
        db.add(machine)
        imported += 1
    db.commit()
    return {"imported": imported, "found": len(places)}
