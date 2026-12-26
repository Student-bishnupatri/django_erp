from datetime import date

from django.conf import settings
from django.contrib import messages
from django.db.models import Sum
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from hr.models import Leave
from hr.security import admin_required, get_current_user, isadmin, login_required


@login_required
def leaves_view(request):
    """Leave page. Employee: request leave + see balance. Admin: see all requests."""
    current_user = get_current_user(request)
    admin_user = isadmin(request)

    if request.method == "POST":
        try:
            start_dt = date.fromisoformat(request.POST.get("start", ""))
            end_dt = date.fromisoformat(request.POST.get("end", ""))
        except ValueError:
            messages.error(request, "Invalid dates")
            return redirect("hr:leaves")

        if end_dt < start_dt:
            messages.error(request, "End date is before start date")
        else:
            days = (end_dt - start_dt).days + 1
            reason = request.POST.get("reason", "")[:300]
            Leave.objects.create(
                user=current_user,
                start_date=start_dt.isoformat(),
                end_date=end_dt.isoformat(),
                days=days,
                reason=reason,
            )
            messages.success(request, "Leave requested")
        return redirect("hr:leaves")

    current_year = str(date.today().year)
    if admin_user:
        rows = list(Leave.objects.select_related("user").order_by("-id")[:300])
        used = 0
    else:
        rows = list(Leave.objects.filter(user=current_user).order_by("-id"))
        used = (
            Leave.objects.filter(
                user=current_user,
                status=Leave.Status.APPROVED,
                start_date__startswith=f"{current_year}-",
            ).aggregate(total=Sum("days"))["total"]
            or 0
        )

    allow = getattr(settings, "HR_ALLOW_LEAVE_DAYS", 18)
    return render(
        request,
        "leaves.html",
        {"rows": rows, "used": used, "allow": allow},
    )


@admin_required
@require_POST
def leave_act_view(request, lid: int, act: str):
    """ADMIN: approve or reject a pending leave."""
    if act not in ("approve", "reject"):
        return HttpResponseBadRequest("Invalid action")

    current_user = get_current_user(request)
    new_status = Leave.Status.APPROVED if act == "approve" else Leave.Status.REJECTED
    Leave.objects.filter(id=lid, status=Leave.Status.PENDING).update(
        status=new_status,
        decided_by=current_user,
    )
    return redirect("hr:leaves")


@admin_required
@require_POST
def leave_delete_view(request, lid: int):
    """ADMIN: delete a leave request (wrong / duplicate entry)."""
    leave = get_object_or_404(Leave, id=lid)
    leave.delete()
    messages.success(request, "Leave request deleted")
    return redirect("hr:leaves")