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
from django.urls import reverse
from django.views.decorators.http import require_POST

from hr.models import Expense, ExpensePayout, User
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
    unpaid_sums = {mn: 0.0 for mn in months}
    per_emp = {}
    for r in rows:
        ym = (r.spent_at or "")[:7]
        amt_val = float(r.amount)
        if ym in sums:
            sums[ym][0] += amt_val
            sums[ym][1] += 1
            if not r.is_paid:
                unpaid_sums[ym] += amt_val
        if ym == months[0]:
            emp_name = r.user.name
            per_emp[emp_name] = per_emp.get(emp_name, 0.0) + amt_val

    selected_user = (
        User.objects.filter(id=int(emp), active=True).first()
        if (admin_user and emp.isdigit())
        else None
    )
    payout_user = selected_user if admin_user else current_user

    user_payouts = {
        p.month: p
        for p in ExpensePayout.objects.filter(month__in=months, user=payout_user)
    }
    all_payouts = {
        p.month: p
        for p in ExpensePayout.objects.filter(month__in=months, user__isnull=True)
    }

    totals = []
    for mn in months:
        p = user_payouts.get(mn) or (all_payouts.get(mn) if not admin_user else None)
        is_paid = bool(p and p.is_paid)
        remaining = 0.0 if is_paid else unpaid_sums[mn]
        totals.append(
            {
                "ym": mn,
                "label": date(int(mn[:4]), int(mn[5:7]), 1).strftime("%B %Y"),
                "total": sums[mn][0],
                "remaining": remaining,
                "count": sums[mn][1],
                "is_paid": is_paid,
                "paid_at": p.paid_at if p else "",
            }
        )

    grand = sum(t["remaining"] for t in totals)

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
def expense_month_paid_view(request, ym: str):
    """ADMIN: mark a month's expenses as paid once; once paid, it stays locked."""
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", ym):
        messages.error(request, "Invalid month.")
        return redirect("hr:expenses")

    emp_id = request.POST.get("emp", "")
    selected_user = (
        User.objects.filter(id=int(emp_id), active=True).first()
        if emp_id.isdigit()
        else None
    )

    payout, _ = ExpensePayout.objects.get_or_create(month=ym, user=selected_user)
    if payout.is_paid:
        messages.info(request, f"{ym} is already marked as Paid.")
    else:
        payout.is_paid = True
        payout.paid_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        payout.save(update_fields=["is_paid", "paid_at"])
        Expense.objects.filter(
            spent_at__startswith=f"{ym}-",
            **({"user": selected_user} if selected_user else {}),
        ).update(is_paid=True, paid_at=payout.paid_at)
        messages.success(request, f"{ym} expenses marked as Paid.")

    url = reverse("hr:expenses")
    if selected_user:
        return redirect(f"{url}?emp={selected_user.id}")
    return redirect(url)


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