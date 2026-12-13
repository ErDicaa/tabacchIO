import time
from typing import Any

import httpx

from app.schemas import OsmTobacconistOut

OVERPASS_ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
OSRM_NEAREST_URL = "https://router.project-osrm.org/nearest/v1/foot"
USER_AGENT = "tabacchIO/0.1 (Italian tobacconist vending map; contact: local)"

# Cache in memoria: bbox arrotondata -> (timestamp, risultati)
_osm_cache: dict[str, tuple[float, list[OsmTobacconistOut]]] = {}
CACHE_TTL_SECONDS = 300


def _parse_bool_tag(value: str | None) -> bool | None:
    if not value:
        return None
    v = value.strip().lower()
    if v in {"yes", "true", "1"}:
        return True
    if v in {"no", "false", "0"}:
        return False
    return None


def _build_address(tags: dict[str, Any]) -> str:
    street = tags.get("addr:street")
    number = tags.get("addr:housenumber")
    city = tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village")
    parts: list[str] = []
    if street:
        parts.append(f"{street} {number}".strip() if number else street)
    if city:
        parts.append(city)
    if parts:
        return ", ".join(parts)
    return tags.get("addr:full") or "Indirizzo non specificato su OSM"


def _parse_overpass_elements(elements: list[dict[str, Any]]) -> list[OsmTobacconistOut]:
    results: list[OsmTobacconistOut] = []
    seen_ids: set[str] = set()
    for el in elements:
        el_type = el.get("type", "node")
        el_id = el.get("id")
        if el_id is None:
            continue
        osm_id = f"{el_type}/{el_id}"
        if osm_id in seen_ids:
            continue

        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lng = el.get("lon") or (el.get("center") or {}).get("lon")
        if lat is None or lng is None:
            continue

        tags = el.get("tags") or {}
        is_vending = tags.get("amenity") == "vending_machine" or tags.get("vending") == "cigarettes"
        ref = tags.get("ref") or tags.get("ref:IT:ADM")
        raw_name = tags.get("name") or tags.get("brand") or tags.get("operator")
        if not raw_name:
            if is_vending:
                raw_name = "Distributore Sigarette"
            elif ref:
                raw_name = f"Tabaccheria n. {ref}"
            else:
                raw_name = "Tabaccheria"
        elif ref and str(ref) not in str(raw_name):
            raw_name = f"{raw_name} (Riv. {ref})"

        card_tag = (
            _parse_bool_tag(tags.get("payment:cards"))
            or _parse_bool_tag(tags.get("payment:credit_cards"))
            or _parse_bool_tag(tags.get("payment:debit_cards"))
            or _parse_bool_tag(tags.get("payment:bancomat"))
            or _parse_bool_tag(tags.get("payment:visa"))
            or _parse_bool_tag(tags.get("payment:mastercard"))
        )
        contactless_tag = _parse_bool_tag(tags.get("payment:contactless"))
        city = tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village")
        phone = tags.get("phone") or tags.get("contact:phone")

        seen_ids.add(osm_id)
        results.append(
            OsmTobacconistOut(
                osm_id=osm_id,
                name=str(raw_name)[:160],
                address=_build_address(tags)[:240],
                city=str(city)[:100] if city else None,
                lat=float(lat),
                lng=float(lng),
                osm_has_vending=is_vending,
                osm_accepts_card=card_tag,
                osm_accepts_contactless=contactless_tag,
                osm_opening_hours=tags.get("opening_hours"),
                osm_phone=str(phone)[:64] if phone else None,
                osm_ref=str(ref)[:32] if ref else None,
            )
        )
    return results


async def fetch_osm_tobacconists(
    min_lat: float,
    max_lat: float,
    min_lng: float,
    max_lng: float,
) -> list[OsmTobacconistOut]:
    # Limita l'ampiezza della query per evitare timeout su Overpass
    if (max_lat - min_lat) > 0.45 or (max_lng - min_lng) > 0.45:
        center_lat = (min_lat + max_lat) / 2
        center_lng = (min_lng + max_lng) / 2
        min_lat, max_lat = center_lat - 0.15, center_lat + 0.15
        min_lng, max_lng = center_lng - 0.15, center_lng + 0.15

    cache_key = f"{min_lat:.2f},{min_lng:.2f},{max_lat:.2f},{max_lng:.2f}"
    cached = _osm_cache.get(cache_key)
    now = time.monotonic()
    if cached and (now - cached[0]) < CACHE_TTL_SECONDS:
        return cached[1]

    bbox = f"{min_lat:.5f},{min_lng:.5f},{max_lat:.5f},{max_lng:.5f}"
    query = f"""
    [out:json][timeout:12];
    (
      node["shop"="tobacco"]({bbox});
      way["shop"="tobacco"]({bbox});
      node["vending"="cigarettes"]({bbox});
    );
    out center 180;
    """

    headers = {"User-Agent": USER_AGENT}
    async with httpx.AsyncClient(timeout=14.0, headers=headers) as client:
        for endpoint in OVERPASS_ENDPOINTS:
            try:
                resp = await client.post(endpoint, data={"data": query})
                if resp.status_code == 200:
                    payload = resp.json()
                    parsed = _parse_overpass_elements(payload.get("elements", []))
                    _osm_cache[cache_key] = (now, parsed)
                    return parsed
            except Exception:
                continue

    return []


async def geocode_italy(query: str) -> list[dict[str, Any]]:
    headers = {"User-Agent": USER_AGENT}
    params = {
        "q": query,
        "format": "json",
        "countrycodes": "it",
        "limit": 5,
        "addressdetails": 1,
    }
    try:
        async with httpx.AsyncClient(timeout=8.0, headers=headers) as client:
            resp = await client.get(NOMINATIM_URL, params=params)
            if resp.status_code != 200:
                return []
            items = resp.json()
            return [
                {
                    "display_name": item.get("display_name", ""),
                    "lat": float(item["lat"]),
                    "lng": float(item["lon"]),
                }
                for item in items
                if "lat" in item and "lon" in item
            ]
    except Exception:
        return []


async def reverse_geocode_italy(lat: float, lng: float) -> dict[str, Any]:
    headers = {"User-Agent": USER_AGENT}
    params = {
        "lat": f"{lat:.6f}",
        "lon": f"{lng:.6f}",
        "format": "json",
        "addressdetails": 1,
        "accept-language": "it",
    }
    try:
        async with httpx.AsyncClient(timeout=8.0, headers=headers) as client:
            resp = await client.get(NOMINATIM_REVERSE_URL, params=params)
            if resp.status_code != 200:
                return {"address": "", "city": ""}
            data = resp.json()
            addr = data.get("address") or {}
            road = addr.get("road") or addr.get("pedestrian") or addr.get("square") or ""
            house = addr.get("house_number") or ""
            city = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("municipality") or ""
            street_part = f"{road} {house}".strip() if road else ""
            full_address = ", ".join(p for p in [street_part, city] if p) or data.get("display_name", "")
            return {"address": full_address[:240], "city": city[:100]}
    except Exception:
        return {"address": "", "city": ""}


async def estimate_ip_location() -> dict[str, Any] | None:
    try:
        async with httpx.AsyncClient(timeout=6.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get("https://ipwho.is/")
            if resp.status_code != 200:
                return None
            data = resp.json()
            if not data.get("success"):
                return None
            lat = data.get("latitude")
            lng = data.get("longitude")
            if lat is None or lng is None:
                return None
            return {
                "lat": float(lat),
                "lng": float(lng),
                "city": data.get("city") or "",
                "approximate": True,
            }
    except Exception:
        return None


async def snap_to_road(lat: float, lng: float) -> tuple[float, float, str | None]:
    """Proietta le coordinate sul segmento stradale/marciapiede più vicino tramite OSRM."""
    url = f"{OSRM_NEAREST_URL}/{lng:.6f},{lat:.6f}"
    try:
        async with httpx.AsyncClient(timeout=6.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(url, params={"number": 1})
            if resp.status_code != 200:
                return lat, lng, None
            waypoints = resp.json().get("waypoints") or []
            if not waypoints:
                return lat, lng, None
            loc = waypoints[0].get("location")
            road_name = waypoints[0].get("name") or None
            if loc and len(loc) == 2:
                # OSRM restituisce [lng, lat]
                snapped_lng, snapped_lat = float(loc[0]), float(loc[1])
                # Evita salti anomali oltre ~150m
                if abs(snapped_lat - lat) < 0.0015 and abs(snapped_lng - lng) < 0.0015:
                    return snapped_lat, snapped_lng, road_name
    except Exception:
        pass
    return lat, lng, None


async def geocode_and_snap_address(address: str, city: str | None = None) -> dict[str, Any] | None:
    """Geocodifica un indirizzo preciso in Italia e lo aggancia alla strada corretta."""
    query = f"{address}, {city}, Italia" if city and city.lower() not in address.lower() else f"{address}, Italia"
    results = await geocode_italy(query)
    if not results:
        return None

    best = results[0]
    raw_lat, raw_lng = best["lat"], best["lng"]
    snapped_lat, snapped_lng, road_name = await snap_to_road(raw_lat, raw_lng)
    street_view_url = f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={snapped_lat:.6f},{snapped_lng:.6f}"

    return {
        "lat": snapped_lat,
        "lng": snapped_lng,
        "raw_lat": raw_lat,
        "raw_lng": raw_lng,
        "snapped": (snapped_lat != raw_lat or snapped_lng != raw_lng),
        "road_name": road_name,
        "display_name": best["display_name"],
        "street_view_url": street_view_url,
    }
