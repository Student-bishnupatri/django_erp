from datetime import datetime
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Max, OuterRef, Subquery, When
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from hr.models import Group, GroupMember, Project, ProjectUpdate, User, Work
from hr.security import admin_required, get_current_user, isadmin, login_required


def _project_statuses():
    return getattr(
        settings,
        "HR_PROJECT_STATUSES",
        ("Planned", "Ongoing", "On Hold", "Completed"),
    )


def _projects_queryset():
    latest_progress = (
        ProjectUpdate.objects.filter(project_id=OuterRef("pk"), progress__isnull=False)
        .order_by("-id")
        .values("progress")[:1]
    )
    return (
        Project.objects.select_related("grp", "grp__leader")
        .annotate(
            n_upd=Count("updates", distinct=True),
            progress=Subquery(latest_progress),
            total=Count("works", distinct=True),
            done=Count(
                Case(
                    When(works__status="Completed", then=1),
                    output_field=IntegerField(),
                ),
                distinct=True,
            ),
            last_update_id=Max("updates__id"),
        )
    )


def is_member(request, project: Project) -> bool:
    """Is the logged-in user a member of the project's group?"""
    current_user = get_current_user(request)
    if not project.grp_id or not current_user:
        return False
    return GroupMember.objects.filter(grp_id=project.grp_id, user=current_user).exists()


def is_leader(request, project: Project) -> bool:
    """Is the logged-in user the leader of the project's group?"""
    current_user = get_current_user(request)
    if not project.grp_id or not project.grp or not current_user:
        return False
    return project.grp.leader_id == current_user.id


def get_project_or_404(request, pid: int) -> Project:
    """Load a project the user is allowed to see (admin: any, others: only their group's)."""
    project = _projects_queryset().filter(id=pid).first()
    if not project or not (isadmin(request) or is_member(request, project)):
        raise Http404("Project not found")
    return project


@login_required
def projects_view(request):
    """Projects table. Admin: all + Add project. Employee: only projects of their groups."""
    current_user = get_current_user(request)
    admin_user = isadmin(request)

    if request.method == "POST":
        if not admin_user:
            raise PermissionDenied("Admin access required.")
        name = request.POST.get("name", "").strip()
        if not name:
            messages.error(request, "Project name is required")
            return redirect("hr:projects")

        grp_raw = request.POST.get("grp_id", "")
        grp_id = int(grp_raw) if grp_raw.isdigit() else None
        Project.objects.create(
            name=name[:120],
            location=request.POST.get("location", "").strip()[:120],
            description=request.POST.get("description", "")[:500],
            grp_id=grp_id,
            status="Planned",
            start_date=request.POST.get("start_date") or None,
            end_date=request.POST.get("end_date") or None,
        )
        messages.success(request, "Project added")
        return redirect("hr:projects")

    qs = _projects_queryset()
    if admin_user:
        rows = list(qs.order_by("-id"))
    else:
        member_grp_ids = GroupMember.objects.filter(user=current_user).values_list("grp_id", flat=True)
        rows = list(qs.filter(grp_id__in=member_grp_ids).order_by("-id"))

    groups = list(Group.objects.order_by("name"))
    return render(
        request,
        "projects.html",
        {
            "rows": rows,
            "groups": groups,
            "pstatus": _project_statuses(),
        },
    )


@login_required
def project_panel_view(request, pid: int):
    """Pop-up content of ONE project: details, status, update form, updates list."""
    current_user = get_current_user(request)
    project = get_project_or_404(request, pid)
    admin_user = isadmin(request)
    leader_user = is_leader(request, project)
    member_user = is_member(request, project)

    see_all = admin_user or leader_user
    ups_qs = ProjectUpdate.objects.filter(project=project).select_related("user")
    if not see_all:
        ups_qs = ups_qs.filter(user=current_user)
    ups = list(ups_qs.order_by("-id")[:100])

    return render(
        request,
        "project_panel.html",
        {
            "p": project,
            "ups": ups,
            "see_all": see_all,
            "can_status": admin_user or leader_user,
            "can_post": admin_user or member_user,
            "pstatus": _project_statuses(),
        },
    )


@login_required
@require_POST
def project_update_view(request, pid: int):
    """Send a project update (to admin + group leader)."""
    current_user = get_current_user(request)
    project = get_project_or_404(request, pid)

    body = request.POST.get("body", "").strip()[:1000]
    prog_raw = request.POST.get("progress", "")
    if len(body) < 3:
        messages.error(request, "Please write the update (what is done, what is pending).")
    else:
        progress = int(prog_raw) if prog_raw.isdigit() and int(prog_raw) <= 100 else None
        ProjectUpdate.objects.create(
            project=project,
            user=current_user,
            body=body,
            progress=progress,
            created=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )
        messages.success(request, "Update sent to admin and group leader")

    return redirect(f"{reverse('hr:projects')}?{urlencode({'open': pid})}")


@login_required
@require_POST
def project_status_view(request, pid: int):
    """Change project status: admin or the leader of that project's group."""
    project = get_project_or_404(request, pid)
    if not (isadmin(request) or is_leader(request, project)):
        raise PermissionDenied("Only admin or group leader can change status.")

    status = request.POST.get("status", "")
    if status not in _project_statuses():
        return HttpResponseBadRequest("Invalid status")

    project.status = status
    project.save(update_fields=["status"])
    messages.success(request, "Status updated")
    return redirect(f"{reverse('hr:projects')}?{urlencode({'open': pid})}")


@admin_required
def project_edit_view(request, pid: int):
    """ADMIN: edit every field of a project."""
    project = get_object_or_404(Project, id=pid)
    statuses = _project_statuses()

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        if not name:
            messages.error(request, "Project name is required")
            return redirect("hr:project_edit", pid=pid)

        grp_raw = request.POST.get("grp_id", "")
        grp_id = int(grp_raw) if grp_raw.isdigit() else None
        status = request.POST.get("status", "")

        project.name = name[:120]
        project.location = request.POST.get("location", "").strip()[:120]
        project.description = request.POST.get("description", "")[:500]
        project.grp_id = grp_id
        project.start_date = request.POST.get("start_date") or None
        project.end_date = request.POST.get("end_date") or None
        if status in statuses:
            project.status = status
        project.save()
        messages.success(request, "Project saved")
        return redirect(f"{reverse('hr:projects')}?{urlencode({'open': pid})}")

    groups = [("", "No group")] + list(
        Group.objects.order_by("name").values_list("id", "name")
    )
    fields = [
        {"name": "name", "label": "Project name", "type": "text", "value": project.name, "required": True},
        {"name": "location", "label": "Location", "type": "text", "value": project.location or ""},
        {
            "name": "grp_id",
            "label": "Group",
            "type": "select",
            "value": project.grp_id or "",
            "options": groups,
        },
        {"name": "start_date", "label": "From date", "type": "date", "value": project.start_date or ""},
        {"name": "end_date", "label": "To date", "type": "date", "value": project.end_date or ""},
        {
            "name": "status",
            "label": "Status",
            "type": "select",
            "value": project.status,
            "options": [(s, s) for s in statuses],
        },
        {"name": "description", "label": "Description", "type": "textarea", "value": project.description or ""},
    ]
    return render(
        request,
        "edit_form.html",
        {
            "title": "Edit project",
            "back": reverse("hr:projects"),
            "fields": fields,
        },
    )


@admin_required
@require_POST
def project_delete_view(request, pid: int):
    """ADMIN: delete a project (unlink works, delete updates, delete project)."""
    project = get_object_or_404(Project, id=pid)
    with transaction.atomic():
        Work.objects.filter(project=project).update(project=None)
        ProjectUpdate.objects.filter(project=project).delete()
        project.delete()
    messages.success(request, "Project deleted")
    return redirect("hr:projects")


@admin_required
@require_POST
def project_update_delete_view(request, uid: int):
    """ADMIN: delete one wrong update."""
    update = get_object_or_404(ProjectUpdate, id=uid)
    project_id = update.project_id
    update.delete()
    messages.success(request, "Update deleted")
    return redirect(f"{reverse('hr:projects')}?{urlencode({'open': project_id})}")