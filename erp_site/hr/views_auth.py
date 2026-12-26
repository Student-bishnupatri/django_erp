# from django.contrib import messages
# from django.contrib.auth.hashers import check_password, make_password
# from django.shortcuts import redirect, render
# from django.views.decorators.http import require_POST

# from hr.models import GroupMember, User
# from hr.security import get_current_user, login_required


# def login_view(request):
#     """Login page. Checks employee ID + hashed password; starts a session on success."""
#     if request.method == "POST":
#         emp_code = request.POST.get("emp_code", "").strip().lower()
#         password = request.POST.get("password", "")

#         user = User.objects.filter(emp_code=emp_code, active=True).first()
#         if user and check_password(password, user.pw_hash):
#             request.session.flush()
#             request.session["hr_uid"] = user.id
#             return redirect("hr:overview")

#         messages.error(request, "Invalid ID or password")

#     return render(request, "login.html")


# @require_POST
# def logout_view(request):
#     """Logout (POST only, CSRF protected). Clears the session."""
#     request.session.flush()
#     return redirect("hr:login")


# @login_required
# def profile_view(request):
#     """My profile page + change-password form (own account only)."""
#     current_user = get_current_user(request)

#     if request.method == "POST":
#         old_pw = request.POST.get("old", "")
#         new_pw = request.POST.get("new", "")

#         if not check_password(old_pw, current_user.pw_hash):
#             messages.error(request, "Current password is wrong")
#         elif len(new_pw) < 8:
#             messages.error(request, "New password needs 8+ characters")
#         else:
#             current_user.pw_hash = make_password(new_pw)
#             current_user.save(update_fields=["pw_hash"])
#             messages.success(request, "Password updated")

#         return redirect("hr:profile")

#     gl = list(
#         GroupMember.objects.filter(user=current_user)
#         .select_related("grp")
#         .values("grp__name")
#     )
#     groups = [{"name": row["grp__name"]} for row in gl]
#     return render(request, "profile.html", {"gl": groups, "user": current_user})
from django.contrib import messages
from django.contrib.auth.hashers import check_password, make_password
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from hr.models import GroupMember, User
from hr.security import get_current_user, login_required


def login_view(request):
    """Login page. Checks employee ID + hashed password; starts a session on success."""
    if request.method == "POST":
        emp_code = request.POST.get("emp_code", "").strip().lower()
        password = request.POST.get("password", "")

        user = User.objects.filter(emp_code=emp_code, active=True).first()
        if user and check_password(password, user.pw_hash):
            request.session.flush()
            request.session["hr_uid"] = user.id

            if user.role == User.Role.ADMIN:
                return redirect("hr:overview")
            return redirect("hr:attendance")

        messages.error(request, "Invalid ID or password")

    return render(request, "login.html")


@require_POST
def logout_view(request):
    """Logout (POST only, CSRF protected). Clears the session."""
    request.session.flush()
    return redirect("hr:login")


@login_required
def profile_view(request):
    """My profile page + change-password form (own account only)."""
    current_user = get_current_user(request)

    if request.method == "POST":
        old_pw = request.POST.get("old", "")
        new_pw = request.POST.get("new", "")

        if not check_password(old_pw, current_user.pw_hash):
            messages.error(request, "Current password is wrong")
        elif len(new_pw) < 8:
            messages.error(request, "New password needs 8+ characters")
        else:
            current_user.pw_hash = make_password(new_pw)
            current_user.save(update_fields=["pw_hash"])
            messages.success(request, "Password updated")

        return redirect("hr:profile")

    gl = list(
        GroupMember.objects.filter(user=current_user)
        .select_related("grp")
        .values("grp__name")
    )
    groups = [{"name": row["grp__name"]} for row in gl]
    return render(request, "profile.html", {"gl": groups, "user": current_user})