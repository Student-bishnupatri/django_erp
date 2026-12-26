from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import F, Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from hr.models import PurchaseOrder
from hr.security import admin_required, get_current_user, isadmin, login_required
from hr.utils import today


def _order_statuses():
    return getattr(
        settings,
        "HR_ORDER_STATUSES",
        (
            "Pending",
            "In Progress",
            "Ready",
            "Dispatched",
            "Delivered",
            "On Hold",
            "Cancelled",
        ),
    )


def _order_fields(post_data) -> dict:
    """Read and clean the purchase-order form fields (shared by add and edit)."""
    return {
        "po_no": post_data.get("po_no", "").strip()[:60],
        "po_date": post_data.get("po_date") or None,
        "customer": post_data.get("customer", "").strip()[:120],
        "delivery_date": post_data.get("delivery_date") or None,
        "item_no": post_data.get("item_no", "").strip()[:60],
        "item_details": post_data.get("item_details", "").strip()[:300],
    }


@login_required
def orders_view(request):
    """Purchase orders table. Everyone can view; admin adds; search + status filter."""
    current_user = get_current_user(request)
    statuses = _order_statuses()

    if request.method == "POST":
        if not isadmin(request):
            raise PermissionDenied("Admin access required.")
        data = _order_fields(request.POST)
        if not data["po_no"] or not data["customer"]:
            messages.error(request, "PO No. and Customer name are required")
        else:
            PurchaseOrder.objects.create(**data, updated_by=current_user)
            messages.success(request, "Order added")
        return redirect("hr:orders")

    qtext = request.GET.get("q", "").strip()
    st = request.GET.get("status", "")

    qs = PurchaseOrder.objects.select_related("updated_by")
    if qtext:
        qs = qs.filter(
            Q(po_no__icontains=qtext)
            | Q(customer__icontains=qtext)
            | Q(item_no__icontains=qtext)
        )
    if st in statuses:
        qs = qs.filter(status=st)

    rows = list(
        qs.order_by(F("delivery_date").asc(nulls_last=True), "-id")
    )

    return render(
        request,
        "orders.html",
        {
            "rows": rows,
            "statuses": statuses,
            "qtext": qtext,
            "st": st,
            "today": today(),
        },
    )


@login_required
@require_POST
def order_update_view(request, oid: int):
    """Any logged-in user can update ONLY status + remark of an order."""
    status = request.POST.get("status", "")
    if status not in _order_statuses():
        return HttpResponseBadRequest("Invalid status")

    current_user = get_current_user(request)
    PurchaseOrder.objects.filter(id=oid).update(
        status=status,
        remark=request.POST.get("remark", "")[:300],
        updated_by=current_user,
        updated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
    )
    messages.success(request, "Order updated")
    return redirect(request.META.get("HTTP_REFERER") or reverse("hr:orders"))


@admin_required
def order_edit_view(request, oid: int):
    """ADMIN: edit every field of an order."""
    order = get_object_or_404(PurchaseOrder, id=oid)
    statuses = _order_statuses()

    if request.method == "POST":
        data = _order_fields(request.POST)
        status = request.POST.get("status", "")
        if not data["po_no"] or not data["customer"]:
            messages.error(request, "PO No. and Customer name are required")
            return redirect("hr:order_edit", oid=oid)

        for key, value in data.items():
            setattr(order, key, value)
        if status in statuses:
            order.status = status
        order.remark = request.POST.get("remark", "")[:300]
        order.updated_by = get_current_user(request)
        order.updated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
        order.save()
        messages.success(request, "Order saved")
        return redirect("hr:orders")

    return render(
        request,
        "order_edit.html",
        {"o": order, "statuses": statuses},
    )


@admin_required
@require_POST
def order_delete_view(request, oid: int):
    """ADMIN: delete an order."""
    order = get_object_or_404(PurchaseOrder, id=oid)
    order.delete()
    messages.success(request, "Order deleted")
    return redirect("hr:orders")