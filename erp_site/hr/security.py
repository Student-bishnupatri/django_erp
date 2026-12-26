from functools import wraps

from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from hr.models import User


def get_current_user(request) -> User | None:
    """Return the active hr.models.User for the current session, or None."""
    if hasattr(request, "_hr_user_loaded"):
        return request._hr_user

    uid = request.session.get("hr_uid")
    user = User.objects.filter(id=uid, active=True).first() if uid else None
    request._hr_user = user
    request._hr_user_loaded = True
    return user


def isadmin(request) -> bool:
    """True if the logged-in user is an admin."""
    user = get_current_user(request)
    return bool(user and user.role == User.Role.ADMIN)


def login_required(view_func):
    """Allow only logged-in hr users."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not get_current_user(request):
            return redirect("hr:login")
        return view_func(request, *args, **kwargs)

    return wrapper


def admin_required(view_func):
    """Allow only active admin hr users (employees get 403 Forbidden)."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user = get_current_user(request)
        if not user:
            return redirect("hr:login")
        if user.role != User.Role.ADMIN:
            raise PermissionDenied("Admin access required.")
        return view_func(request, *args, **kwargs)

    return wrapper