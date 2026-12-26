from django.contrib import messages
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from hr.models import Group, GroupMember, User
from hr.security import admin_required, get_current_user
from hr.utils import field


@admin_required
def employees_view(request):
    """ADMIN: list all employees and add a new one."""
    if request.method == "POST":
        code = request.POST.get("emp_code", "").strip().lower()
        name = request.POST.get("name", "").strip()
        password = request.POST.get("password", "")
        dept = request.POST.get("dept", "").strip() or "General"
        phone = request.POST.get("phone", "").strip()
        designation = request.POST.get("designation", "").strip()

        if not code or not name or len(password) < 8:
            messages.error(request, "Name, ID and 8+ char password required")
        elif User.objects.filter(emp_code=code).exists():
            messages.error(request, "ID already exists")
        else:
            User.objects.create(
                emp_code=code,
                name=name,
                dept=dept,
                role=User.Role.EMPLOYEE,
                pw_hash=make_password(password),
                phone=phone,
                designation=designation,
                active=True,
            )
            messages.success(request, "Employee added")
        return redirect("hr:employees")

    rows = User.objects.order_by("-active", "name")
    return render(request, "employees.html", {"rows": rows})


@admin_required
@require_POST
def employee_act_view(request, uid: int, act: str):
    """ADMIN: deactivate / activate an employee, or reset their password."""
    current_user = get_current_user(request)
    if uid == current_user.id:
        messages.warning(request, "You cannot change your own account here. Use Profile.")
        return redirect("hr:employees")

    target = get_object_or_404(User, id=uid)

    if act == "deactivate":
        target.active = False
        target.save(update_fields=["active"])
        messages.success(request, "Employee deactivated")
    elif act == "activate":
        target.active = True
        target.save(update_fields=["active"])
        messages.success(request, "Employee activated")
    elif act == "reset":
        pw = request.POST.get("password", "")
        if len(pw) < 8:
            messages.error(request, "Password must be at least 8 characters")
        else:
            target.pw_hash = make_password(pw)
            target.save(update_fields=["pw_hash"])
            messages.success(request, "Password reset done")
    else:
        return HttpResponseBadRequest("Invalid action")

    return redirect("hr:employees")


@admin_required
def employee_edit_view(request, uid: int):
    """ADMIN: edit name / department / designation / phone."""
    target = get_object_or_404(User, id=uid)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        if not name:
            messages.error(request, "Name is required")
            return redirect("hr:employee_edit", uid=uid)

        target.name = name[:80]
        target.dept = (request.POST.get("dept", "").strip()[:60]) or "General"
        target.designation = request.POST.get("designation", "").strip()[:60]
        target.phone = request.POST.get("phone", "").strip()[:20]
        target.save(update_fields=["name", "dept", "designation", "phone"])
        messages.success(request, "Employee saved")
        return redirect("hr:employees")

    fields = [
        field("name", "Full name", "text", target.name, required=True),
        field("dept", "Department", "text", target.dept),
        field("designation", "Designation", "text", target.designation),
        field("phone", "Phone", "text", target.phone),
    ]
    return render(
        request,
        "edit_form.html",
        {
            "title": f"Edit employee: {target.emp_code}",
            "back": "/employees",
            "fields": fields,
        },
    )


@admin_required
@require_POST
def employee_delete_view(request, uid: int):
    """ADMIN: delete an employee only when no protected records are linked."""
    current_user = get_current_user(request)
    if not current_user:
        return redirect("hr:login")
    if uid == current_user.id:
        messages.warning(request, "You cannot delete your own account.")
        return redirect("hr:employees")

    target = get_object_or_404(User, id=uid)

    try:
        with transaction.atomic():
            GroupMember.objects.filter(user=target).delete()
            Group.objects.filter(leader=target).update(leader=None)
            target.delete()
        messages.success(request, "Employee deleted")
    except IntegrityError:
        messages.error(
            request,
            "This employee has records (attendance / work / expenses ...), so delete is blocked. Use Deactivate: the records stay safe.",
        )

    return redirect("hr:employees")