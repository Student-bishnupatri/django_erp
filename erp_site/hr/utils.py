from datetime import date, datetime

from hr.models import Attendance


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


def get_paid_leave_balance(user, as_of: date | None = None) -> int:
    """2 paid leaves/month (carry-forward) + 1 comp-off per Sunday worked."""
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