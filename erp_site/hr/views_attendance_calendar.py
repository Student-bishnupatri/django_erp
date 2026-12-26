import calendar
import re
from collections import defaultdict
from datetime import date, timedelta

from django.conf import settings
from django.shortcuts import render

from hr.models import Attendance, Leave, User
from hr.security import get_current_user, isadmin, login_required
from hr.utils import today

LABELS = {
    "present": "Present",
    "absent": "Absent",
    "half": "Half day",
    "paid_leave": "Paid leave",
    "off": "Week off",
    "none": "No data",
}


def hours_between(t_in, t_out):
    """'09:00','17:30' -> 8.5 (None if a time is missing/invalid)."""
    try:
        h1, m1 = map(int, t_in.split(":"))
        h2, m2 = map(int, t_out.split(":"))
        return (h2 * 60 + m2 - h1 * 60 - m1) / 60
    except Exception:
        return None


def build_month(user: User, month: str, recs: dict, leave_days: set):
    """Work out the colour of every day of `month` for ONE employee."""
    y, m = int(month[:4]), int(month[5:7])
    first_weekday, n_days = calendar.monthrange(y, m)  # Monday = 0
    joined = user.created.strftime("%Y-%m-%d") if user.created else ""
    t = today()

    week_off_days = getattr(settings, "HR_WEEK_OFF_DAYS", (6,))
    half_day_below = getattr(settings, "HR_HALF_DAY_BELOW_HOURS", 4)

    cells = [{"st": "blank"} for _ in range((first_weekday + 1) % 7)]  # Sunday-first grid
    counts = {"present": 0, "absent": 0, "half": 0, "paid_leave": 0, "off": 0}

    for d in range(1, n_days + 1):
        iso = f"{y:04d}-{m:02d}-{d:02d}"
        rec = recs.get(iso)
        if rec and rec.status == Attendance.Status.PAID_LEAVE:
            st = "paid_leave"
        elif rec and rec.check_in:
            hrs = hours_between(rec.check_in, rec.check_out) if rec.check_out else None
            st = "half" if hrs is not None and hrs < half_day_below else "present"
        elif joined and iso < joined:
            st = "none"
        elif date(y, m, d).weekday() in week_off_days and iso < t:
            st = "off"
        elif iso < t:
            st = "absent"
        else:
            st = "none"

        if st in counts:
            counts[st] += 1

        cells.append(
            {
                "st": st,
                "d": d,
                "iso": iso,
                "label": LABELS[st],
                "today": iso == t,
                "rec": rec,
                "leave": st == "absent" and iso in leave_days,
                "comp_off": bool(rec and rec.comp_off_earned),
            }
        )

    return cells, counts


def month_range(month: str):
    y, m = int(month[:4]), int(month[5:7])
    last = calendar.monthrange(y, m)[1]
    return f"{y:04d}-{m:02d}-01", f"{y:04d}-{m:02d}-{last:02d}"


def shift_month(month: str, step: int) -> str:
    y, m = int(month[:4]), int(month[5:7]) - 1 + step
    return f"{y + m // 12:04d}-{m % 12 + 1:02d}"


@login_required
def view_attendance_view(request):
    """Calendar page. Admin: ?emp=ID shows one employee, otherwise a summary table of everyone."""
    current_user = get_current_user(request)
    admin_user = isadmin(request)

    month = request.GET.get("month", "")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        month = today()[:7]

    first, last = month_range(month)

    if admin_user:
        users = list(
            User.objects.filter(role=User.Role.EMPLOYEE, active=True).order_by("name")
        )
    else:
        users = [current_user]

    user_ids = [u.id for u in users]
    recs = defaultdict(dict)
    leaves = defaultdict(set)

    if user_ids:
        for r in Attendance.objects.filter(day__range=(first, last), user_id__in=user_ids):
            recs[r.user_id][r.day] = r

        approved_leaves = Leave.objects.filter(
            status=Leave.Status.APPROVED,
            start_date__lte=last,
            end_date__gte=first,
            user_id__in=user_ids,
        )
        for r in approved_leaves:
            try:
                d = date.fromisoformat(r.start_date)
                end = date.fromisoformat(r.end_date)
            except ValueError:
                continue
            while d <= end:
                leaves[r.user_id].add(d.isoformat())
                d += timedelta(days=1)

    if admin_user:
        eid = request.GET.get("emp", "")
        sel = next((u for u in users if str(u.id) == eid), None)
    else:
        sel = current_user

    ctx = {
        "month": month,
        "prev": shift_month(month, -1),
        "nxt": shift_month(month, 1),
        "users": users,
        "sel": sel,
        "month_name": date(int(month[:4]), int(month[5:7]), 1).strftime("%b %Y"),
    }

    if sel:
        ctx["cells"], ctx["counts"] = build_month(
            sel, month, recs[sel.id], leaves[sel.id]
        )
    else:
        ctx["rows"] = [
            (u, build_month(u, month, recs[u.id], leaves[u.id])[1]) for u in users
        ]

    return render(request, "view_attendance.html", ctx)