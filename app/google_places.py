import os
from typing import Any

import httpx

GOOGLE_PLACES_TEXT_URL = "https://places.googleapis.com/v1/places:searchText"


def get_google_api_key() -> str | None:
    key = os.getenv("GOOGLE_PLACES_API_KEY", "").strip()
    return key if key else None


async def search_google_places_tobacconists(
    lat: float,
    lng: float,
    radius_m: float = 2500.0,
    query: str = "tabaccheria distributore automatico sigarette",
) -> list[dict[str, Any]]:
    """
    Interroga ufficialmente Google Places API (New) se GOOGLE_PLACES_API_KEY è configurata.
    Restituisce nome, indirizzo, coordinate, telefono, orari, rating e informazioni pagamenti.
    """
    api_key = get_google_api_key()
    if not api_key:
        return []

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.formattedAddress,places.location,"
            "places.nationalPhoneNumber,places.regularOpeningHours,places.rating,"
            "places.paymentOptions"
        ),
    }
    body = {
        "textQuery": query,
        "languageCode": "it",
        "regionCode": "IT",
        "maxResultCount": 20,
        "locationBias": {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": min(max(radius_m, 500.0), 10000.0),
            }
        },
    }

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(GOOGLE_PLACES_TEXT_URL, headers=headers, json=body)
            if resp.status_code != 200:
                return []
            places = resp.json().get("places") or []
    except Exception:
        return []

    parsed: list[dict[str, Any]] = []
    for p in places:
        loc = p.get("location") or {}
        if "latitude" not in loc or "longitude" not in loc:
            continue
        name = (p.get("displayName") or {}).get("text") or "Tabaccheria"
        address = p.get("formattedAddress") or "Indirizzo non disponibile"
        payment = p.get("paymentOptions") or {}
        accepts_card = bool(payment.get("acceptsCreditCards") or payment.get("acceptsDebitCards"))
        accepts_nfc = bool(payment.get("acceptsNfc"))
        hours_lines = (p.get("regularOpeningHours") or {}).get("weekdayDescriptions") or []
        opening_hours = " | ".join(hours_lines[:2]) if hours_lines else None

        parsed.append(
            {
                "google_place_id": p.get("id"),
                "name": name[:160],
                "address": address[:240],
                "lat": float(loc["latitude"]),
                "lng": float(loc["longitude"]),
                "phone": p.get("nationalPhoneNumber"),
                "opening_hours": opening_hours[:240] if opening_hours else None,
                "google_rating": p.get("rating"),
                "accepts_card": accepts_card or accepts_nfc,
                "accepts_contactless": accepts_nfc,
            }
        )
    return parsed
