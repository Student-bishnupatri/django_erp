from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from hr.models import Group, GroupMember, Project, User, Work
from hr.security import admin_required, get_current_user, isadmin, login_required
from hr.utils import today


def _work_statuses():
    return getattr(
        settings,
        "HR_WORK_STATUSES",
        ("Pending", "Ongoing", "Completed", "Others"),
    )


def led_member_ids(user_id: int) -> list[int]:
    """IDs of employees in the groups that the logged-in user leads."""
    return list(
        GroupMember.objects.filter(grp__leader_id=user_id)
        .values_list("user_id", flat=True)
        .distinct()
    )


@login_required
def works_view(request):
    """Work list. Admin: all work. Leader: own + group members. Employee: own."""
    current_user = get_current_user(request)
    admin_user = isadmin(request)
    led = [] if admin_user else led_member_ids(current_user.id)
    statuses = _work_statuses()

    if request.method == "POST":
        uid_raw = request.POST.get("user_id", "")
        try:
            uid = int(uid_raw)
        except ValueError:
            return HttpResponseBadRequest("Invalid employee")

        if not admin_user and uid not in led:
            raise PermissionDenied("Not allowed to assign work to this employee.")

        kind = request.POST.get("kind", "")
        body = request.POST.get("body", "").strip()
        project_raw = request.POST.get("project_id", "")
        project_id = int(project_raw) if project_raw.isdigit() else None

        if kind in ("Daily", "Weekly") and body:
            Work.objects.create(
                user_id=uid,
                kind=kind,
                day=request.POST.get("day") or today(),
                body=body,
                created_by=current_user,
                project_id=project_id,
            )
            messages.success(request, "Work assigned")
        return redirect("hr:works")

    base_qs = Work.objects.select_related("user", "project")
    if admin_user:
        rows = list(base_qs.order_by("-day", "-id")[:300])
        emps = list(
            User.objects.filter(role=User.Role.EMPLOYEE, active=True)
            .order_by("name")
            .values("id", "name")
        )
        projs = list(Project.objects.order_by("name").values("id", "name"))
        editable = []
    else:
        editable = [current_user.id] + led
        rows = list(base_qs.filter(user_id__in=editable).order_by("-day", "-id")[:300])
        emps = (
            list(
                User.objects.filter(active=True, id__in=led)
                .order_by("name")
                .values("id", "name")
            )
            if led
            else []
        )
        projs = (
            list(
                Project.objects.filter(grp__leader_id=current_user.id)
                .distinct()
                .order_by("name")
                .values("id", "name")
            )
            if led
            else []
        )

    return render(
        request,
        "works.html",
        {
            "rows": rows,
            "emps": emps,
            "today": today(),
            "statuses": statuses,
            "projects": projs,
            "editable": editable,
            "can_assign": admin_user or bool(led),
        },
    )


@login_required
@require_POST
def work_status_view(request, wid: int):
    """Update status + remark. Allowed: owner, their group leader, admin."""
    current_user = get_current_user(request)
    status = request.POST.get("status", "")
    work = get_object_or_404(Work, id=wid)
    if status not in _work_statuses():
        return HttpResponseBadRequest("Invalid status")

    if (
        not isadmin(request)
        and work.user_id != current_user.id
        and work.user_id not in led_member_ids(current_user.id)
    ):
        raise PermissionDenied("Not allowed to update this work item.")

    work.status = status
    work.remark = request.POST.get("remark", "")[:300]
    work.done_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    work.save(update_fields=["status", "remark", "done_at"])
    return redirect(request.META.get("HTTP_REFERER") or reverse("hr:works"))


@login_required
@require_POST
def work_delete_view(request, wid: int):
    """Delete a work item: admin, or the person who created it."""
    current_user = get_current_user(request)
    qs = Work.objects.filter(id=wid)
    if not isadmin(request):
        qs = qs.filter(created_by=current_user)
    qs.delete()
    return redirect("hr:works")


@login_required
@require_POST
def work_done_view(request, wid: int):
    """One-click 'Mark completed' button (used on attendance notes). Owner only."""
    current_user = get_current_user(request)
    Work.objects.filter(id=wid, user=current_user).exclude(status="Completed").update(
        status="Completed",
        done_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
    )
    return redirect(request.META.get("HTTP_REFERER") or reverse("hr:works"))


@admin_required
def work_edit_view(request, wid: int):
    """ADMIN: edit a work item completely."""
    work = get_object_or_404(Work, id=wid)

    if request.method == "POST":
        body = request.POST.get("body", "").strip()
        uid_raw = request.POST.get("user_id", "")
        kind = request.POST.get("kind", "")
        try:
            uid = int(uid_raw)
        except ValueError:
            return HttpResponseBadRequest("Invalid employee")

        if not body or kind not in ("Daily", "Weekly"):
            messages.error(request, "Work text is required")
            return redirect("hr:work_edit", wid=wid)

        proj_raw = request.POST.get("project_id", "")
        project_id = int(proj_raw) if proj_raw.isdigit() else None

        work.user_id = uid
        work.project_id = project_id
        work.kind = kind
        work.day = request.POST.get("day") or work.day
        work.body = body
        work.save(update_fields=["user", "project", "kind", "day", "body"])
        messages.success(request, "Work saved")
        return redirect("hr:works")

    emps = list(
        User.objects.filter(Q(role=User.Role.EMPLOYEE, active=True) | Q(id=work.user_id))
        .order_by("name")
        .values_list("id", "name")
    )
    projs = [("", "No project")] + list(
        Project.objects.order_by("name").values_list("id", "name")
    )
    fields = [
        {"name": "user_id", "label": "Employee", "type": "select", "value": work.user_id, "options": emps},
        {
            "name": "project_id",
            "label": "Project",
            "type": "select",
            "value": work.project_id or "",
            "options": projs,
        },
        {
            "name": "kind",
            "label": "Type",
            "type": "select",
            "value": work.kind or "Daily",
            "options": [("Daily", "Daily"), ("Weekly", "Weekly")],
        },
        {"name": "day", "label": "Date", "type": "date", "value": work.day},
        {"name": "body", "label": "Work", "type": "textarea", "value": work.body, "required": True},
    ]
    return render(
        request,
        "edit_form.html",
        {
            "title": "Edit work",
            "back": reverse("hr:works"),
            "fields": fields,
        },
    )