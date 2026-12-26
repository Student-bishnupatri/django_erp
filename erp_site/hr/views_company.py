from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render

from hr.models import Company
from hr.security import isadmin, login_required


@login_required
def company_view(request):
    """Company profile. Everyone can view; only admin can edit."""
    if request.method == "POST":
        if not isadmin(request):
            raise PermissionDenied("Admin access required.")

        defaults = {
            "name": request.POST.get("name", "")[:500],
            "address": request.POST.get("address", "")[:500],
            "phone": request.POST.get("phone", "")[:500],
            "email": request.POST.get("email", "")[:500],
            "about": request.POST.get("about", "")[:500],
        }
        Company.objects.update_or_create(id=1, defaults=defaults)
        messages.success(request, "Company profile saved")
        return redirect("hr:company")

    c = Company.objects.filter(id=1).first()
    return render(request, "company.html", {"c": c})