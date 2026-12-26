from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from hr.models import Emergency
from hr.security import admin_required, get_current_user, isadmin, login_required


@login_required
def emergency_view(request):
    """SOS page. Employee: send an alert (with location). Admin: see all alerts."""
    current_user = get_current_user(request)
    admin_user = isadmin(request)

    if request.method == "POST":
        if admin_user:
            raise PermissionDenied("Admins cannot send SOS alerts.")

        lat_raw = request.POST.get("latitude", "")
        lon_raw = request.POST.get("longitude", "")
        try:
            lat = float(lat_raw)
            lon = float(lon_raw)
        except (TypeError, ValueError):
            lat = None
            lon = None

        message = request.POST.get("message", "").strip()[:500] or "Emergency!"
        Emergency.objects.create(
            user=current_user,
            message=message,
            lat=lat,
            lon=lon,
        )
        messages.success(request, "Emergency alert sent to admin")
        return redirect("hr:emergency")

    qs = Emergency.objects.select_related("user")
    if admin_user:
        rows = list(qs.order_by("-id")[:200])
    else:
        rows = list(qs.filter(user=current_user).order_by("-id")[:50])

    return render(request, "emergency.html", {"rows": rows})


@admin_required
@require_POST
def sos_resolve_view(request, eid: int):
    """ADMIN: mark an emergency as resolved."""
    current_user = get_current_user(request)
    Emergency.objects.filter(id=eid).update(
        status="Resolved",
        resolved_by=current_user.id,
    )
    return redirect("hr:emergency")


@admin_required
@require_POST
def sos_delete_view(request, eid: int):
    """ADMIN: delete an alert (for example a test alert)."""
    alert = get_object_or_404(Emergency, id=eid)
    alert.delete()
    messages.success(request, "Alert deleted")
    return redirect("hr:emergency")