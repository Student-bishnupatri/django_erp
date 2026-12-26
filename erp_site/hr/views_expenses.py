import base64
import os
import re
import secrets
from datetime import date, datetime

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from hr.models import Expense, User
from hr.security import admin_required, get_current_user, isadmin, login_required


def _bills_dir() -> str:
    uploads = str(getattr(settings, "UPLOAD_DIR", settings.BASE_DIR / "uploads"))
    return os.path.join(uploads, "bills")


def _bill_limit() -> float:
    return float(getattr(settings, "HR_EXPENSE_BILL_LIMIT", 100))


def _history_months_count() -> int:
    return int(getattr(settings, "HR_EXPENSE_HISTORY_MONTHS", 2))


def recent_months() -> list[str]:
    """['2026-12', '2026-11'] = current month first, then previous months."""
    y, m = date.today().year, date.today().month
    out = []
    for _ in range(_history_months_count()):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


def _render_expenses_page(request, form=None):
    current_user = get_current_user(request)
    admin_user = isadmin(request)
    months = recent_months()
    cutoff = f"{months[-1]}-01"

    qs = Expense.objects.filter(spent_at__gte=cutoff).select_related("user")
    emp = request.GET.get("emp", "")
    if not admin_user:
        qs = qs.filter(user=current_user)
    elif emp.isdigit():
        qs = qs.filter(user_id=int(emp))

    rows = list(qs.order_by("-spent_at"))

    sums = {mn: [0.0, 0] for mn in months}
    per_emp = {}
    for r in rows:
        ym = (r.spent_at or "")[:7]
        if ym in sums:
            sums[ym][0] += float(r.amount)
            sums[ym][1] += 1
        if ym == months[0]:
            emp_name = r.user.name
            per_emp[emp_name] = per_emp.get(emp_name, 0.0) + float(r.amount)

    totals = [
        (date(int(mn[:4]), int(mn[5:7]), 1).strftime("%B %Y"), sums[mn][0], sums[mn][1])
        for mn in months
    ]
    grand = sum(t[1] for t in totals)

    emps = (
        list(User.objects.filter(active=True).order_by("name").values("id", "name"))
        if admin_user
        else []
    )

    return render(
        request,
        "expenses.html",
        {
            "rows": rows,
            "totals": totals,
            "grand": grand,
            "per_emp": sorted(per_emp.items()),
            "limit": _bill_limit(),
            "months": len(months),
            "form": form or {},
            "emp": emp,
            "emps": emps,
        },
    )


@login_required
def expenses_view(request):
    """Expenses page: add form on top, history months, month totals at bottom."""
    if request.method == "GET":
        return _render_expenses_page(request)

    current_user = get_current_user(request)
    form = request.POST
    desc = form.get("description", "").strip()[:300]
    limit = _bill_limit()

    try:
        amount = round(float(form.get("amount", "")), 2)
        if not (0 < amount <= 10_000_000):
            raise ValueError("Amount out of range")
    except ValueError:
        messages.error(request, "Please enter a valid amount.")
        return _render_expenses_page(request, form)

    if len(desc) < 3:
        messages.error(request, "Description is required (what was bought and why).")
        return _render_expenses_page(request, form)

    data = form.get("bill", "")
    raw = None
    if data:
        try:
            if not data.startswith("data:image/jpeg;base64,"):
                raise ValueError("Invalid image format")
            raw = base64.b64decode(data.split(",", 1)[1], validate=True)
            if not (1000 < len(raw) < 2_500_000):
                raise ValueError("Invalid image size")
        except Exception:
            messages.error(request, "The bill photo is not valid. Please choose it again.")
            return _render_expenses_page(request, form)

    if amount > limit and not raw:
        messages.error(
            request,
            f"For amounts above Rs {limit:g} the bill photo is mandatory.",
        )
        return _render_expenses_page(request, form)

    filename = None
    if raw:
        bills_dir = _bills_dir()
        os.makedirs(bills_dir, exist_ok=True)
        filename = (
            f"{current_user.id}_{datetime.now().strftime('%Y%m%d%H%M%S')}_"
            f"{secrets.token_hex(3)}.jpg"
        )
        with open(os.path.join(bills_dir, filename), "wb") as fh:
            fh.write(raw)

    Expense.objects.create(
        user=current_user,
        amount=amount,
        description=desc,
        bill_image=filename,
        spent_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    messages.success(request, f"Expense saved: Rs {amount:.2f}")
    return redirect("hr:expenses")


@login_required
def bill_view(request, name: str):
    """Show a bill photo. Admin can open all; an employee can open only their own."""
    current_user = get_current_user(request)
    match = re.fullmatch(r"(\d+)_\d{14}_[0-9a-f]{6}\.jpg", name)
    if not match or (not isadmin(request) and int(match.group(1)) != current_user.id):
        raise Http404("Bill not found")

    bills_dir = os.path.abspath(_bills_dir())
    file_path = os.path.abspath(os.path.join(bills_dir, name))
    if os.path.commonpath([bills_dir, file_path]) != bills_dir or not os.path.isfile(file_path):
        raise Http404("Bill not found")

    return FileResponse(open(file_path, "rb"), content_type="image/jpeg")


@admin_required
@require_POST
def expense_paid_view(request, eid: int):
    """ADMIN: mark an expense as paid once; once paid, it stays locked."""
    expense = get_object_or_404(Expense, id=eid)
    if expense.is_paid:
        messages.info(request, "This expense is already marked as Paid.")
    else:
        expense.is_paid = True
        expense.paid_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        expense.save(update_fields=["is_paid", "paid_at"])
        messages.success(request, "Expense marked as Paid.")
    return redirect("hr:expenses")


@admin_required
def expense_edit_view(request, eid: int):
    """Disabled: expenses cannot be edited."""
    messages.info(request, "Expenses cannot be edited.")
    return redirect("hr:expenses")


@admin_required
@require_POST
def expense_delete_view(request, eid: int):
    """Disabled: expenses cannot be deleted."""
    raise PermissionDenied("Expenses cannot be deleted.")