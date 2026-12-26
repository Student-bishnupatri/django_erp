from datetime import date

from django.conf import settings
from django.contrib.staticfiles import finders
from django.db.models import Q, Sum, Value
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render

from hr.models import Attendance, Leave, Project, User, Work
from hr.security import admin_required, isadmin, login_required
from hr.utils import today


@login_required
def home_view(request):
    """Landing page: send the user to the right dashboard for their role."""
    return redirect("hr:overview" if isadmin(request) else "hr:attendance")


def sw_view(request):
    """Service worker must be served from the site root so it can control all pages (PWA)."""
    path = finders.find("sw.js")
    if not path:
        raise Http404("sw.js not found")
    with open(path, "rb") as f:
        return HttpResponse(f.read(), content_type="application/javascript")


def manifest_view(request):
    """PWA manifest: lets phones install the site like an app."""
    path = finders.find("manifest.json")
    if not path:
        raise Http404("manifest.json not found")
    with open(path, "rb") as f:
        return HttpResponse(f.read(), content_type="application/manifest+json")


@admin_required
def overview_view(request):
    """ADMIN home: counts + leave balance table."""
    n = User.objects.filter(role=User.Role.EMPLOYEE, active=True).count()
    p = Attendance.objects.filter(day=today()).count()
    pend = Leave.objects.filter(status=Leave.Status.PENDING).count()

    current_year = str(date.today().year)
    rows = list(
        User.objects.filter(role=User.Role.EMPLOYEE, active=True)
        .annotate(
            used=Coalesce(
                Sum(
                    "leaves__days",
                    filter=Q(
                        leaves__status=Leave.Status.APPROVED,
                        leaves__start_date__startswith=f"{current_year}-",
                    ),
                ),
                Value(0),
            )
        )
        .order_by("name")
        .values("name", "dept", "used")
    )

    st = {
        "proj": Project.objects.filter(status="Ongoing").count(),
        "wp": Work.objects.filter(status__in=["Pending", "Ongoing"]).count(),
        "wd": Work.objects.filter(status="Completed").count(),
    }

    return render(
        request,
        "overview.html",
        {
            "n": n,
            "p": p,
            "pend": pend,
            "rows": rows,
            "allow": getattr(settings, "HR_ALLOW_LEAVE_DAYS", 18),
            "st": st,
        },
    )