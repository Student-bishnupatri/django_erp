from datetime import datetime

from django.core.exceptions import PermissionDenied
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404, redirect, render

from hr.models import Message, User
from hr.security import get_current_user, isadmin, login_required


@login_required
def chat_view(request):
    """Chat start. Admin: inbox of all employees. Employee: jumps to their own private thread."""
    current_user = get_current_user(request)
    if not isadmin(request):
        return redirect("hr:chat_thread", eid=current_user.id)

    latest_msg = Message.objects.filter(emp_id=OuterRef("pk")).order_by("-id")
    rows = list(
        User.objects.filter(role=User.Role.EMPLOYEE, active=True)
        .annotate(
            last=Subquery(latest_msg.values("body")[:1]),
            lastat=Subquery(latest_msg.values("created")[:1]),
            unread=Count(
                "received_messages",
                filter=Q(
                    received_messages__sender_id=F("pk"),
                    received_messages__read_by_admin=False,
                ),
            ),
        )
        .order_by("-unread", "-lastat", "name")
        .values("id", "name", "last", "lastat", "unread")
    )
    return render(request, "chat_list.html", {"rows": rows})


@login_required
def chat_thread_view(request, eid: int):
    """One private thread (employee <-> admin). Nobody else can open it. Marks messages as read."""
    current_user = get_current_user(request)
    admin_user = isadmin(request)

    if not admin_user and eid != current_user.id:
        raise PermissionDenied("You cannot access another employee's chat thread.")

    emp = get_object_or_404(User, id=eid, role=User.Role.EMPLOYEE)

    if request.method == "POST":
        body = request.POST.get("body", "").strip()[:1000]
        if body:
            Message.objects.create(
                emp=emp,
                sender=current_user,
                body=body,
                created=datetime.now().strftime("%Y-%m-%d %H:%M"),
                read_by_admin=admin_user,
                read_by_emp=not admin_user,
            )
        return redirect("hr:chat_thread", eid=eid)

    if admin_user:
        Message.objects.filter(emp=emp, sender=emp).update(read_by_admin=True)
    else:
        Message.objects.filter(emp=emp, read_by_emp=False).exclude(sender=emp).update(
            read_by_emp=True
        )

    msgs = list(
        Message.objects.filter(emp=emp)
        .select_related("sender")
        .order_by("id")[:300]
    )
    return render(request, "chat.html", {"msgs": msgs, "emp": emp})