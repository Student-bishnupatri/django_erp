from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Prefetch, When
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from hr.models import Group, GroupMember, Project, User, Work
from hr.security import admin_required, get_current_user, isadmin, login_required


def group_details(groups_qs):
    """Details for the admin table: members, projects, and task counts of every group."""
    group_ids = [g.id for g in groups_qs]
    info = {
        gid: {"members": [], "projects": [], "total": 0, "done": 0}
        for gid in group_ids
    }
    if not group_ids:
        return info

    memberships = (
        GroupMember.objects.filter(grp_id__in=group_ids)
        .select_related("user")
        .order_by("user__name")
    )
    for m in memberships:
        info[m.grp_id]["members"].append(m.user.name)

    projects = (
        Project.objects.filter(grp_id__in=group_ids)
        .order_by("-id")
        .values("grp_id", "name", "status")
    )
    for p in projects:
        info[p["grp_id"]]["projects"].append(
            {"name": p["name"], "status": p["status"]}
        )

    task_stats = (
        Work.objects.filter(project__grp_id__in=group_ids)
        .values("project__grp_id")
        .annotate(
            total=Count("id"),
            done=Count(
                Case(
                    When(status="Completed", then=1),
                    output_field=IntegerField(),
                )
            ),
        )
    )
    for row in task_stats:
        gid = row["project__grp_id"]
        info[gid]["total"] = row["total"]
        info[gid]["done"] = row["done"] or 0

    return info


@login_required
def groups_view(request):
    """Groups page. Admin: details table + create/edit/delete. Employee: only groups they belong to."""
    current_user = get_current_user(request)
    admin_user = isadmin(request)

    if request.method == "POST":
        if not admin_user:
            raise PermissionDenied("Admin access required.")
        name = request.POST.get("name", "").strip()
        if name and not Group.objects.filter(name=name).exists():
            Group.objects.create(name=name)
            messages.success(request, "Group created")
        return redirect("hr:groups")

    base_qs = Group.objects.select_related("leader").prefetch_related(
        Prefetch("groupmember_set", queryset=GroupMember.objects.only("grp_id", "user_id"))
    )
    if admin_user:
        gl = list(base_qs.order_by("name"))
    else:
        gl = list(
            base_qs.filter(groupmember__user=current_user)
            .distinct()
            .order_by("name")
        )

    mem = {}
    for g in gl:
        mem[g.id] = [m.user_id for m in g.groupmember_set.all()]

    emps = list(
        User.objects.filter(active=True, role=User.Role.EMPLOYEE)
        .order_by("name")
        .values("id", "name")
    )
    info = group_details(gl) if admin_user else {}

    return render(
        request,
        "groups.html",
        {"gl": gl, "mem": mem, "info": info, "emps": emps},
    )


@admin_required
@require_POST
def group_save_view(request, gid: int):
    """ADMIN: save group name, leader, and members (leader is auto-added as a member)."""
    grp = get_object_or_404(Group, id=gid)

    raw_members = request.POST.getlist("m")
    member_ids = sorted({int(x) for x in raw_members if x.isdigit()})

    leader_raw = request.POST.get("leader", "")
    leader_id = int(leader_raw) if leader_raw.isdigit() else None
    leader_user = User.objects.filter(id=leader_id).first() if leader_id else None
    if leader_user and leader_user.id not in member_ids:
        member_ids.append(leader_user.id)

    name = request.POST.get("name", "").strip()

    with transaction.atomic():
        if name:
            if Group.objects.filter(name=name).exclude(id=gid).exists():
                messages.error(request, "Another group already has this name")
            else:
                grp.name = name

        grp.leader = leader_user
        grp.save(update_fields=["name", "leader"])

        GroupMember.objects.filter(grp=grp).delete()
        valid_users = User.objects.filter(id__in=member_ids).values_list("id", flat=True)
        GroupMember.objects.bulk_create(
            [GroupMember(grp=grp, user_id=uid) for uid in valid_users],
            ignore_conflicts=True,
        )

    messages.success(request, f"Group saved: {len(member_ids)} member(s)")
    return redirect("hr:groups")


@admin_required
@require_POST
def group_delete_view(request, gid: int):
    """ADMIN: delete a group (projects of that group become ungrouped)."""
    grp = get_object_or_404(Group, id=gid)
    with transaction.atomic():
        GroupMember.objects.filter(grp=grp).delete()
        Project.objects.filter(grp=grp).update(grp=None)
        grp.delete()
    messages.success(request, "Group deleted")
    return redirect("hr:groups")