from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from hr.models import Holiday
from hr.security import admin_required, login_required


@login_required
def holidays_view(request):
    year = request.GET.get("year", "2027").strip()
    qs = Holiday.objects.all()
    if year.isdigit():
        qs = qs.filter(day__startswith=f"{year}-")
    return render(
        request,
        "holidays.html",
        {
            "holidays": list(qs.order_by("day")),
            "year": year or "all",
        },
    )


@admin_required
@require_POST
def holiday_add_view(request):
    day = request.POST.get("day", "").strip()
    name = request.POST.get("name", "").strip()[:160]
    if not day or not name:
        messages.error(request, "Date and holiday name are required.")
        return redirect("hr:holidays")
    Holiday.objects.update_or_create(day=day, defaults={"name": name})
    messages.success(request, f"Saved holiday: {day} - {name}")
    return redirect(f"/holidays?year={day[:4]}")