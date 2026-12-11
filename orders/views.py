from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from dashboard.role_gate import role_required
from hall.models import DiningTable
from menu.models import MenuItem
from .models import Order, OrderItem


@role_required("waiter")
def waiter_desk(request):
    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create_order":
            table_id = request.POST.get("table")
            guest_note = request.POST.get("guest_note", "").strip()
            try:
                table = DiningTable.objects.get(pk=table_id)
                order = Order(
                    table=table,
                    waiter=request.user if request.user.is_authenticated else None,
                    source=Order.Source.WAITER,
                    status=Order.Status.NEW,
                    guest_note=guest_note,
                )
                order.save()
                if table.status == DiningTable.Status.FREE:
                    table.status = DiningTable.Status.OCCUPIED
                    table.save(update_fields=["status"])
                messages.success(request, f"Buyurtma {order.number} ochildi (Stol №{table.number}).")
            except DiningTable.DoesNotExist:
                messages.error(request, "Stol topilmadi.")
            except ValidationError as exc:
                messages.error(request, "; ".join(exc.messages))

        elif action == "add_item":
            order_id = request.POST.get("order_id")
            menu_item_id = request.POST.get("menu_item")
            qty_raw = request.POST.get("quantity", "1").strip()
            note = request.POST.get("special_instructions", "").strip()
            try:
                order = get_object_or_404(Order, pk=order_id)
                menu_item = get_object_or_404(MenuItem, pk=menu_item_id, is_available=True)
                qty = max(1, int(qty_raw))
                OrderItem.objects.create(
                    order=order,
                    menu_item=menu_item,
                    quantity=qty,
                    special_instructions=note,
                )
                if order.status == Order.Status.NEW:
                    order.status = Order.Status.PREPARING
                    order.save(update_fields=["status"])
                messages.success(request, f"{menu_item.name} x{qty} buyurtmaga qo‘shildi.")
            except ValueError:
                messages.error(request, "Soni noto‘g‘ri kiritildi.")

        elif action == "mark_served":
            item_id = request.POST.get("item_id")
            item = get_object_or_404(OrderItem, pk=item_id)
            item.kitchen_status = OrderItem.KitchenStatus.SERVED
            item.save(update_fields=["kitchen_status"])
            messages.success(request, f"{item.menu_item.name} mehmon stoliga tortildi.")

        return redirect("orders:waiter")

    tables = DiningTable.objects.filter(is_active=True).select_related("zone")
    menu_items = MenuItem.objects.filter(is_available=True).select_related("category")
    open_orders = (
        Order.objects.exclude(status__in=[Order.Status.CLOSED, Order.Status.CANCELLED])
        .select_related("table", "table__zone")
        .prefetch_related("items__menu_item")
    )

    context = {
        "active_nav": "waiter",
        "tables": tables,
        "menu_items": menu_items,
        "open_orders": open_orders,
    }
    return render(request, "orders/waiter.html", context)


@role_required("kitchen")
def kitchen_kds(request):
    if request.method == "POST":
        item_id = request.POST.get("item_id")
        next_status = request.POST.get("kitchen_status")
        valid_statuses = {
            OrderItem.KitchenStatus.QUEUED,
            OrderItem.KitchenStatus.COOKING,
            OrderItem.KitchenStatus.READY,
        }
        if item_id and next_status in valid_statuses:
            item = get_object_or_404(OrderItem, pk=item_id)
            item.kitchen_status = next_status
            item.save(update_fields=["kitchen_status"])
            messages.success(request, f"{item.menu_item.name} — {item.get_kitchen_status_display()}.")
        return redirect("orders:kitchen")

    kitchen_items = list(
        OrderItem.objects.exclude(
            kitchen_status__in=[
                OrderItem.KitchenStatus.SERVED,
                OrderItem.KitchenStatus.CANCELLED,
            ]
        )
        .exclude(order__status__in=[Order.Status.CLOSED, Order.Status.CANCELLED])
        .select_related("order", "order__table", "order__table__zone", "menu_item")
        .order_by("created_at")
    )

    queued_count = sum(1 for x in kitchen_items if x.kitchen_status == OrderItem.KitchenStatus.QUEUED)
    cooking_count = sum(1 for x in kitchen_items if x.kitchen_status == OrderItem.KitchenStatus.COOKING)
    ready_count = sum(1 for x in kitchen_items if x.kitchen_status == OrderItem.KitchenStatus.READY)

    if kitchen_items:
        avg_val = sum(x.menu_item.prep_minutes for x in kitchen_items) / len(kitchen_items)
        avg_prep = round(avg_val, 1)
    else:
        avg_prep = 0

    dish_totals = {}
    for row in OrderItem.objects.exclude(kitchen_status=OrderItem.KitchenStatus.CANCELLED).select_related("menu_item"):
        dish_totals[row.menu_item.name] = dish_totals.get(row.menu_item.name, 0) + row.quantity

    top_dishes = [
        {"name": name, "qty": qty}
        for name, qty in sorted(dish_totals.items(), key=lambda pair: pair[1], reverse=True)[:5]
    ]

    context = {
        "active_nav": "kitchen",
        "kitchen_items": kitchen_items,
        "queued_count": queued_count,
        "cooking_count": cooking_count,
        "ready_count": ready_count,
        "avg_prep": avg_prep,
        "top_dishes": top_dishes,
    }
    return render(request, "orders/kitchen.html", context)