import base64
import json
import os
import re
from datetime import date, datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from hr.models import Attendance, User, Work
from hr.security import get_current_user, isadmin, login_required
from hr.utils import get_paid_leave_balance, today

try:
    from hr.geo import reverse_geocode as _external_reverse_geocode
except ImportError:
    _external_reverse_geocode = None

_COORD_ONLY_RE = re.compile(r"^\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*$")


def _uploads_dir() -> str:
    return str(getattr(settings, "UPLOAD_DIR", settings.BASE_DIR / "uploads"))


def _reverse_geocode_safe(lat: float, lon: float) -> str:
    if _external_reverse_geocode is not None:
        try:
            addr = (_external_reverse_geocode(lat, lon) or "").strip()
            if addr and not _COORD_ONLY_RE.match(addr):
                return addr[:500]
        except Exception as exc:
            print(f"[geo] hr.geo error: {exc}")

    key = f"geo:v4:{round(lat, 5)}:{round(lon, 5)}"
    cached = cache.get(key)
    if cached and not _COORD_ONLY_RE.match(str(cached)):
        return str(cached)

    try:
        bdc_params = urlencode(
            {
                "latitude": round(lat, 6),
                "longitude": round(lon, 6),
                "localityLanguage": "en",
            }
        )
        bdc_req = Request(
            f"https://api.bigdatacloud.net/data/reverse-geocode-client?{bdc_params}"
        )
        with urlopen(bdc_req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            parts = [
                data.get("locality") or data.get("city"),
                data.get("principalSubdivision") or "",
                data.get("postcode"),
                data.get("countryName"),
            ]
            addr = ", ".join([str(p).strip() for p in parts if p and str(p).strip()])[:500]
            if addr and not _COORD_ONLY_RE.match(addr):
                cache.set(key, addr, timeout=60 * 60 * 24 * 7)
                return addr
    except Exception as exc:
        print(f"[geo] bigdatacloud error: {exc}")

    return f"{lat:.5f}, {lon:.5f}"


@login_required
def attendance_view(request):
    """Attendance page. Employee: today panel + own history. Admin: all records (filter by month/employee)."""
    current_user = get_current_user(request)
    admin_user = isadmin(request)

    month = request.GET.get("month", "")
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        month = today()[:7]
    emp = request.GET.get("emp", "")

    ref_year, ref_month = map(int, month.split("-"))
    as_of_date = date(ref_year, ref_month, 1)
    if f"{ref_year:04d}-{ref_month:02d}" == today()[:7]:
        as_of_date = date.today()

    if admin_user:
        qs = Attendance.objects.filter(day__startswith=f"{month}-").select_related("user")
        if emp.isdigit():
            qs = qs.filter(user_id=int(emp))
        rows = list(qs.order_by("-day", "-check_in"))
        emps = list(
            User.objects.filter(role=User.Role.EMPLOYEE)
            .order_by("name")
            .values("id", "name")
        )
        selected_emp = (
            User.objects.filter(id=int(emp), role=User.Role.EMPLOYEE).first()
            if emp.isdigit()
            else None
        )
        paid_leave_balance = (
            get_paid_leave_balance(selected_emp, as_of=as_of_date) if selected_emp else None
        )
        return render(
            request,
            "attendance.html",
            {
                "rows": rows,
                "td": None,
                "notes": [],
                "month": month,
                "emp": emp,
                "emps": emps,
                "paid_leave_balance": paid_leave_balance,
            },
        )

    rows = list(
        Attendance.objects.filter(user=current_user, day__startswith=f"{month}-").order_by("-day")
    )
    td = Attendance.objects.filter(user=current_user, day=today()).first()
    notes = list(
        Work.objects.filter(
            user=current_user,
            kind=Work.Kind.DAILY,
            day=today(),
        ).order_by("id")
    )
    paid_leave_balance = get_paid_leave_balance(current_user, as_of=date.today())
    return render(
        request,
        "attendance.html",
        {
            "rows": rows,
            "td": td,
            "notes": notes,
            "month": month,
            "emp": "",
            "emps": [],
            "paid_leave_balance": paid_leave_balance,
        },
    )


@login_required
@require_POST
def mark_view(request, act: str):
    """Punch In / Punch Out / Paid Leave. Saves readable address text and holiday/Sunday comp-off."""
    current_user = get_current_user(request)
    if isadmin(request):
        return HttpResponseBadRequest("Invalid attendance action")

    day_str = today()

    if act == "paid_leave":
        balance = get_paid_leave_balance(current_user, as_of=date.today())
        if balance <= 0:
            messages.error(request, "No Paid Leave balance remaining.")
            return redirect("hr:attendance")

        att, created = Attendance.objects.get_or_create(
            user=current_user,
            day=day_str,
            defaults={"status": Attendance.Status.PAID_LEAVE},
        )
        if not created:
            if att.status == Attendance.Status.PAID_LEAVE:
                messages.info(request, "Paid Leave is already marked for today.")
            else:
                messages.error(request, "Attendance is already marked for today.")
        else:
            messages.success(
                request,
                f"Paid Leave marked. Remaining balance: {balance - 1}",
            )
        return redirect("hr:attendance")

    if act not in ("in", "out"):
        return HttpResponseBadRequest("Invalid attendance action")

    img = request.POST.get("selfie", "")
    try:
        lat = float(request.POST["latitude"])
        lon = float(request.POST["longitude"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Invalid coordinates")
        if not img.startswith("data:image/jpeg;base64,"):
            raise ValueError("Invalid image format")
        raw = base64.b64decode(img.split(",", 1)[1], validate=True)
        if not (1000 < len(raw) < 2_000_000):
            raise ValueError("Invalid image size")
    except Exception:
        messages.error(request, "Selfie and location are required")
        return redirect("hr:attendance")

    uploads = _uploads_dir()
    os.makedirs(uploads, exist_ok=True)
    filename = f"{current_user.id}_{day_str}_{act}.jpg"
    with open(os.path.join(uploads, filename), "wb") as fh:
        fh.write(raw)

    now = datetime.now().strftime("%H:%M")
    address = _reverse_geocode_safe(lat, lon)

    if act == "in":
        att, created = Attendance.objects.get_or_create(
            user=current_user,
            day=day_str,
            defaults={
                "status": Attendance.Status.PRESENT,
                "check_in": now,
                "in_selfie": filename,
                "in_lat": lat,
                "in_lon": lon,
                "in_address": address,
            },
        )
        if not created and (not att.in_address or _COORD_ONLY_RE.match(att.in_address)):
            att.in_lat = lat
            att.in_lon = lon
            att.in_address = address
            if not att.check_in:
                att.check_in = now
            if not att.in_selfie:
                att.in_selfie = filename
            att.save()

        if created and att.comp_off_earned:
            messages.success(
                request,
                "Holiday/Sunday attendance saved! +1 Paid Leave added to your balance.",
            )
        else:
            messages.success(request, "Attendance saved")
    else:
        att = Attendance.objects.filter(
            user=current_user,
            day=day_str,
            check_out__isnull=True,
        ).first()
        if att:
            att.check_out = now
            att.out_selfie = filename
            att.out_lat = lat
            att.out_lon = lon
            att.out_address = address
            if att.status == Attendance.Status.PAID_LEAVE:
                att.status = Attendance.Status.PRESENT
            att.save()
            messages.success(request, "Attendance saved")
        else:
            messages.info(request, "No open check-in found for today.")

    return redirect("hr:attendance")


@login_required
def selfie_view(request, name: str):
    """Serve a selfie image. Admin sees all; an employee can only open their own photos."""
    current_user = get_current_user(request)
    match = re.fullmatch(r"(\d+)_\d{4}-\d{2}-\d{2}_(in|out)\.jpg", name)
    if not match or (not isadmin(request) and int(match.group(1)) != current_user.id):
        raise Http404("Selfie not found")

    uploads = os.path.abspath(_uploads_dir())
    file_path = os.path.abspath(os.path.join(uploads, name))
    if os.path.commonpath([uploads, file_path]) != uploads or not os.path.isfile(file_path):
        raise Http404("Selfie not found")

    return FileResponse(open(file_path, "rb"), content_type="image/jpeg")


def attendance_edit_view(request, aid: int):
    messages.info(request, "Attendance records cannot be edited.")
    return redirect("hr:attendance")


def attendance_delete_view(request, aid: int):
    raise PermissionDenied("Attendance records cannot be deleted.")