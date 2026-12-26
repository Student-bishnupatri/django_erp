# from django.contrib import admin
# from .models import (
#     Attendance,
#     Company,
#     Emergency,
#     Expense,
#     Group,
#     GroupMember,
#     Leave,
#     Message,
#     Project,
#     ProjectUpdate,
#     PurchaseOrder,
#     User,
#     Work,
# )


# @admin.register(User)
# class UserAdmin(admin.ModelAdmin):
#     list_display = ("emp_code", "name", "role", "dept", "designation", "active")
#     list_filter = ("role", "dept", "active")
#     search_fields = ("emp_code", "name", "phone")
#     ordering = ("emp_code",)
#     readonly_fields = ("created",)
#     exclude = ("pw_hash",)


# admin.site.register([
#     Attendance,
#     Company,
#     Emergency,
#     Expense,
#     Group,
#     GroupMember,
#     Leave,
#     Message,
#     Project,
#     ProjectUpdate,
#     PurchaseOrder,
#     Work,
# ])
from django import forms
from django.contrib import admin
from django.contrib.auth.hashers import make_password
from .models import (
    Attendance,
    Company,
    Emergency,
    Expense,
    Group,
    GroupMember,
    Leave,
    Message,
    Project,
    ProjectUpdate,
    PurchaseOrder,
    User,
    Work,
)


class UserAdminForm(forms.ModelForm):
    password = forms.CharField(
        label="Password",
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text="Required for new employees. Leave blank when editing to keep the current password.",
    )

    class Meta:
        model = User
        fields = ("emp_code", "name", "role", "dept", "designation", "phone", "active")

    def clean_password(self):
        password = self.cleaned_data.get("password")
        if not self.instance.pk and not password:
            raise forms.ValidationError("Password is required when creating an employee.")
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        raw_password = self.cleaned_data.get("password")
        if raw_password:
            user.pw_hash = make_password(raw_password)
        if commit:
            user.save()
        return user


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    form = UserAdminForm
    list_display = ("emp_code", "name", "role", "dept", "designation", "active")
    list_filter = ("role", "dept", "active")
    search_fields = ("emp_code", "name", "phone")
    ordering = ("emp_code",)
    readonly_fields = ("created",)


admin.site.register([
    Attendance,
    Company,
    Emergency,
    Expense,
    Group,
    GroupMember,
    Leave,
    Message,
    Project,
    ProjectUpdate,
    PurchaseOrder,
    Work,
])