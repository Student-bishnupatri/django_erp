from django.db.models import F

from hr.models import Emergency, Message
from hr.security import get_current_user


def hr_context(request):
    """Template helpers matching Flask's user, unread chat count, and open SOS count."""
    current_user = get_current_user(request)

    if not current_user:
        unread = 0
    elif current_user.role == "admin":
        unread = Message.objects.filter(
            sender_id=F("emp_id"),
            read_by_admin=False,
        ).count()
    else:
        unread = (
            Message.objects.filter(
                emp=current_user,
                read_by_emp=False,
            )
            .exclude(sender_id=F("emp_id"))
            .count()
        )

    sos = Emergency.objects.filter(status="Open").count()

    return {
        "hr_user": current_user,
        "unread": unread,
        "sos": sos,
    }