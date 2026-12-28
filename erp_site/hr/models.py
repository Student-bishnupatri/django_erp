from datetime import date
from django.db import models


class User(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        EMPLOYEE = "employee", "Employee"

    emp_code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    dept = models.CharField(max_length=120, default="General")
    role = models.CharField(max_length=16, choices=Role.choices)
    pw_hash = models.CharField(max_length=255)
    active = models.BooleanField(default=True)
    created = models.DateTimeField(auto_now_add=True)
    phone = models.CharField(max_length=32, blank=True, null=True)
    designation = models.CharField(max_length=120, blank=True, null=True)

    class Meta:
        db_table = "users"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=["admin", "employee"]),
                name="users_role_valid",
            )
        ]

    def __str__(self) -> str:
        return f"{self.emp_code} - {self.name}"


class Company(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    name = models.CharField(max_length=200, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    phone = models.CharField(max_length=32, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    about = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "company"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(id=1),
                name="company_singleton_id_1",
            )
        ]

    def __str__(self) -> str:
        return self.name or "Company"


class Group(models.Model):
    name = models.CharField(max_length=120, unique=True)
    leader = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="led_groups",
        db_column="leader_id",
    )
    members = models.ManyToManyField(
        User,
        through="GroupMember",
        related_name="erp_groups",
    )

    class Meta:
        db_table = "grps"

    def __str__(self) -> str:
        return self.name


class GroupMember(models.Model):
    grp = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        db_column="grp_id",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        db_column="user_id",
    )

    class Meta:
        db_table = "grp_members"
        constraints = [
            models.UniqueConstraint(
                fields=["grp", "user"],
                name="grp_members_pk",
            )
        ]


class Project(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)
    location = models.CharField(max_length=200, blank=True, null=True)
    grp = models.ForeignKey(
        Group,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="projects",
        db_column="grp_id",
    )
    status = models.CharField(max_length=32, default="Planned")
    start_date = models.CharField(max_length=32, blank=True, null=True)
    end_date = models.CharField(max_length=32, blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "projects"

    def __str__(self) -> str:
        return self.name


class Holiday(models.Model):
    day = models.CharField(max_length=32, unique=True)  # YYYY-MM-DD
    name = models.CharField(max_length=160)
    is_optional = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "holidays"
        ordering = ["day"]

    def __str__(self) -> str:
        return f"{self.day} - {self.name}"


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "Present", "Present"
        ABSENT = "Absent", "Absent"
        HALF_DAY = "Half Day", "Half Day"
        PAID_LEAVE = "Paid Leave", "Paid Leave"
        HOLIDAY = "Holiday", "Holiday"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="attendances",
        db_column="user_id",
    )
    day = models.CharField(max_length=32)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PRESENT,
    )
    is_holiday = models.BooleanField(
        default=False,
        help_text="True when the date is a Sunday or listed in the Holiday table.",
    )
    comp_off_earned = models.BooleanField(
        default=False,
        help_text="True when the employee worked on a Sunday or holiday and earned +1 Paid Leave.",
    )
    check_in = models.CharField(max_length=64, blank=True, null=True)
    check_out = models.CharField(max_length=64, blank=True, null=True)
    in_selfie = models.CharField(max_length=255, blank=True, null=True)
    in_lat = models.FloatField(blank=True, null=True)
    in_lon = models.FloatField(blank=True, null=True)
    in_address = models.CharField(max_length=500, blank=True, null=True)
    out_selfie = models.CharField(max_length=255, blank=True, null=True)
    out_lat = models.FloatField(blank=True, null=True)
    out_lon = models.FloatField(blank=True, null=True)
    out_address = models.CharField(max_length=500, blank=True, null=True)

    class Meta:
        db_table = "attendance"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "day"],
                name="attendance_user_day_uniq",
            )
        ]

    def save(self, *args, **kwargs):
        day_str = str(self.day)[:10]
        try:
            d = date.fromisoformat(day_str)
            is_sunday = d.weekday() == 6
        except (ValueError, TypeError):
            is_sunday = False

        is_company_holiday = (
            bool(day_str)
            and Holiday.objects.filter(day=day_str).exists()
        )
        self.is_holiday = is_sunday or is_company_holiday

        # Working on a Sunday or company holiday earns +1 Paid Leave (comp-off)
        self.comp_off_earned = self.is_holiday and self.status in (
            self.Status.PRESENT,
            self.Status.HALF_DAY,
        )
        super().save(*args, **kwargs)


class Leave(models.Model):
    class Status(models.TextChoices):
        PENDING = "Pending", "Pending"
        APPROVED = "Approved", "Approved"
        REJECTED = "Rejected", "Rejected"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="leaves",
        db_column="user_id",
    )
    start_date = models.CharField(max_length=32)
    end_date = models.CharField(max_length=32)
    days = models.IntegerField()
    reason = models.TextField(blank=True, null=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    decided_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="decided_leaves",
        db_column="decided_by",
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "leaves"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["Pending", "Approved", "Rejected"]),
                name="leaves_status_valid",
            )
        ]


class Work(models.Model):
    class Kind(models.TextChoices):
        DAILY = "Daily", "Daily"
        WEEKLY = "Weekly", "Weekly"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="works",
        db_column="user_id",
    )
    kind = models.CharField(
        max_length=16,
        choices=Kind.choices,
        blank=True,
        null=True,
    )
    day = models.CharField(max_length=32)
    body = models.TextField()
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="created_works",
        db_column="created_by",
    )
    status = models.CharField(max_length=32, default="Pending")
    done_at = models.CharField(max_length=64, blank=True, null=True)
    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="works",
        db_column="project_id",
    )
    remark = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "works"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__isnull=True) | models.Q(kind__in=["Daily", "Weekly"]),
                name="works_kind_valid",
            )
        ]


class Emergency(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="emergencies",
        db_column="user_id",
    )
    message = models.TextField(blank=True, null=True)
    lat = models.FloatField(blank=True, null=True)
    lon = models.FloatField(blank=True, null=True)
    status = models.CharField(max_length=32, default="Open")
    created = models.DateTimeField(auto_now_add=True)
    resolved_by = models.IntegerField(blank=True, null=True)

    class Meta:
        db_table = "emergencies"


class PurchaseOrder(models.Model):
    po_no = models.CharField(max_length=100)
    po_date = models.CharField(max_length=32, blank=True, null=True)
    customer = models.CharField(max_length=200)
    delivery_date = models.CharField(max_length=32, blank=True, null=True)
    item_no = models.CharField(max_length=100, blank=True, null=True)
    item_details = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=32, default="Pending")
    remark = models.TextField(blank=True, null=True)
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="updated_orders",
        db_column="updated_by",
    )
    updated_at = models.CharField(max_length=64, blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "purchase_orders"


class Message(models.Model):
    emp = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="received_messages",
        db_column="emp_id",
    )
    sender = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="sent_messages",
        db_column="sender_id",
    )
    body = models.TextField()
    created = models.CharField(max_length=64, blank=True, null=True)
    read_by_admin = models.BooleanField(default=False)
    read_by_emp = models.BooleanField(default=False)

    class Meta:
        db_table = "messages"


class Expense(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="expenses",
        db_column="user_id",
    )
    amount = models.FloatField()
    description = models.TextField()
    bill_image = models.CharField(max_length=255, blank=True, null=True)
    spent_at = models.CharField(max_length=64)
    is_paid = models.BooleanField(default=False)
    paid_at = models.CharField(max_length=64, blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "expenses"


class ExpensePayout(models.Model):
    month = models.CharField(max_length=7)  # e.g. "2026-12"
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        blank=True,
        null=True,
        related_name="expense_payouts",
        db_column="user_id",
    )
    is_paid = models.BooleanField(default=False)
    paid_at = models.CharField(max_length=64, blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "expense_payouts"
        constraints = [
            models.UniqueConstraint(
                fields=["month", "user"],
                name="expense_payouts_month_user_uniq",
            )
        ]


class ProjectUpdate(models.Model):
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="updates",
        db_column="project_id",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="project_updates",
        db_column="user_id",
    )
    body = models.TextField()
    progress = models.IntegerField(blank=True, null=True)
    created = models.CharField(max_length=64)

    class Meta:
        db_table = "project_updates"