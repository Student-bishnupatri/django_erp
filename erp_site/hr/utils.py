from datetime import date, datetime
import time
import requests

from hr.models import Attendance

_GEOCODE_CACHE: dict[tuple[float, float], tuple[float, str]] = {}
_GEOCODE_TTL_SECONDS = 3600


def today() -> str:
    """Today's date as text, e.g. '2026-12-14' (same format stored in the database)."""
    return date.today().isoformat()


def dmy(v) -> str:
    """Format '2026-12-14' -> '14/12/2026'."""
    try:
        return datetime.strptime(v, "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return v or ""


def field(name, label, type="text", value="", options=None, required=False) -> dict:
    """Describe ONE input of the generic edit page (templates/edit_form.html).
    type: text | textarea | date | time | number | select (for select pass options=[(value, label), ...]).
    """
    return {
        "name": name,
        "label": label,
        "type": type,
        "value": "" if value is None else value,
        "options": options or [],
        "required": required,
    }


def reverse_geocode(lat, lon) -> str:
    """Convert latitude/longitude to a readable street address."""
    if lat is None or lon is None:
        return ""
    try:
        lat_f = round(float(lat), 5)
        lon_f = round(float(lon), 5)
    except (TypeError, ValueError):
        return ""

    key = (lat_f, lon_f)
    now = time.time()
    cached = _GEOCODE_CACHE.get(key)
    if cached and (now - cached[0]) < _GEOCODE_TTL_SECONDS:
        return cached[1]

    address = ""
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={
                "lat": lat_f,
                "lon": lon_f,
                "format": "json",
                "addressdetails": 1,
                "zoom": 18,
            },
            headers={"User-Agent": "EnigmaERP/1.0 (attendance-geocoder)"},
            timeout=5,
        )
        if resp.status_code == 200:
            data = resp.json() or {}
            address = (data.get("display_name") or "").strip()[:500]
    except Exception:
        address = ""

    result = address or f"{lat_f}, {lon_f}"
    _GEOCODE_CACHE[key] = (now, result)
    return result


def get_paid_leave_balance(user, as_of: date | None = None) -> int:
    """2 paid leaves/month (carry-forward) + 1 comp-off per Sunday/holiday worked."""
    ref_date = as_of or date.today()
    start = user.created.date() if getattr(user, "created", None) else ref_date

    months_elapsed = (ref_date.year - start.year) * 12 + (ref_date.month - start.month) + 1
    if months_elapsed < 1:
        months_elapsed = 1

    monthly_earned = months_elapsed * 2
    sunday_bonus = Attendance.objects.filter(
        user=user,
        comp_off_earned=True,
        day__lte=ref_date.isoformat(),
    ).count()
    used = Attendance.objects.filter(
        user=user,
        status=Attendance.Status.PAID_LEAVE,
        day__lte=ref_date.isoformat(),
    ).count()

    return max(0, monthly_earned + sunday_bonus - used)