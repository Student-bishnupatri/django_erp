from django.urls import path

from hr import (
    views_attendance,
    views_attendance_calendar,
    views_auth,
    views_chat,
    views_company,
    views_emergency,
    views_employees,
    views_expenses,
    views_groups,
    views_leaves,
    views_main,
    views_orders,
    views_projects,
    views_works,
)

app_name = "hr"

urlpatterns = [
    # Main & PWA
    path("", views_main.home_view, name="home"),
    path("sw.js", views_main.sw_view, name="sw"),
    path("manifest.json", views_main.manifest_view, name="manifest"),
    path("overview", views_main.overview_view, name="overview"),
    # Auth & profile
    path("login", views_auth.login_view, name="login"),
    path("logout", views_auth.logout_view, name="logout"),
    path("profile", views_auth.profile_view, name="profile"),
    # Employees (admin)
    path("employees", views_employees.employees_view, name="employees"),
    path("employees/<int:uid>/edit", views_employees.employee_edit_view, name="employee_edit"),
    path("employees/<int:uid>/delete", views_employees.employee_delete_view, name="employee_delete"),
    path("employees/<int:uid>/<str:act>", views_employees.employee_act_view, name="employee_act"),
    # Company
    path("company", views_company.company_view, name="company"),
    # Groups
    path("groups", views_groups.groups_view, name="groups"),
    path("groups/<int:gid>/save", views_groups.group_save_view, name="group_save"),
    path("groups/<int:gid>/delete", views_groups.group_delete_view, name="group_delete"),
    # Attendance & selfies
    path("attendance", views_attendance.attendance_view, name="attendance"),
    path("attendance/<str:act>", views_attendance.mark_view, name="attendance_mark"),
    path("selfie/<str:name>", views_attendance.selfie_view, name="selfie"),
    # path("attendance/<int:aid>/edit", views_attendance.attendance_edit_view, name="attendance_edit"),
    # path("attendance/<int:aid>/delete", views_attendance.attendance_delete_view, name="attendance_delete"),
    path("calendar", views_attendance_calendar.view_attendance_view, name="calendar"),
    # Leaves
    path("leaves", views_leaves.leaves_view, name="leaves"),
    path("leaves/<int:lid>/delete", views_leaves.leave_delete_view, name="leave_delete"),
    path("leaves/<int:lid>/<str:act>", views_leaves.leave_act_view, name="leave_act"),
    # Works
    path("works", views_works.works_view, name="works"),
    path("works/<int:wid>/status", views_works.work_status_view, name="work_status"),
    path("works/<int:wid>/delete", views_works.work_delete_view, name="work_delete"),
    path("works/<int:wid>/done", views_works.work_done_view, name="work_done"),
    path("works/<int:wid>/edit", views_works.work_edit_view, name="work_edit"),
    # Projects
    path("projects", views_projects.projects_view, name="projects"),
    path("projects/<int:pid>/panel", views_projects.project_panel_view, name="project_panel"),
    path("projects/<int:pid>/update", views_projects.project_update_view, name="project_update"),
    path("projects/<int:pid>/status", views_projects.project_status_view, name="project_status"),
    path("projects/<int:pid>/edit", views_projects.project_edit_view, name="project_edit"),
    path("projects/<int:pid>/delete", views_projects.project_delete_view, name="project_delete"),
    path(
        "projects/updates/<int:uid>/delete",
        views_projects.project_update_delete_view,
        name="project_update_delete",
    ),
    # Orders
    path("orders", views_orders.orders_view, name="orders"),
    path("orders/<int:oid>/update", views_orders.order_update_view, name="order_update"),
    path("orders/<int:oid>/edit", views_orders.order_edit_view, name="order_edit"),
    path("orders/<int:oid>/delete", views_orders.order_delete_view, name="order_delete"),
    # Expenses & bills
    path("expenses", views_expenses.expenses_view, name="expenses"),
    path("bill/<str:name>", views_expenses.bill_view, name="bill"),
    path("expenses/<int:eid>/paid", views_expenses.expense_paid_view, name="expense_paid"),
    path("expenses/<int:eid>/delete", views_expenses.expense_delete_view, name="expense_delete"),
    path("expenses/<int:eid>/edit", views_expenses.expense_edit_view, name="expense_edit"),
    path("expenses/<int:eid>/paid", views_expenses.expense_paid_view, name="expense_paid"),
    # Chat
    path("chat", views_chat.chat_view, name="chat"),
    path("chat/<int:eid>", views_chat.chat_thread_view, name="chat_thread"),
    # Emergency (SOS)
    path("emergency", views_emergency.emergency_view, name="emergency"),
    path("emergency/<int:eid>/resolve", views_emergency.sos_resolve_view, name="sos_resolve"),
    path("emergency/<int:eid>/delete", views_emergency.sos_delete_view, name="sos_delete"),
]

