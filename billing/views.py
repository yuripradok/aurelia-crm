from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from dashboard.role_gate import role_required
from orders.models import Order
from .models import CashShift, Payment


@role_required("cashier")
def cashier_desk(request):
    open_shift = CashShift.objects.filter(status=CashShift.Status.OPEN).order_by("-opened_at").first()

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "open_shift":
            if open_shift:
                messages.warning(request, f"Smena #{open_shift.pk} allaqachon ochiq.")
                return redirect("billing:desk")

            cash_raw = request.POST.get("opening_cash", "0").strip().replace(",", ".")
            note = request.POST.get("note", "").strip()
            try:
                opening_cash = Decimal(cash_raw)
                if opening_cash < Decimal("0.00"):
                    raise InvalidOperation
                actor = request.user if request.user.is_authenticated else None
                if actor is None:
                    messages.error(request, "Smena ochish uchun tizimga kiring (/admin/login/ yoki admin foydalanuvchi).")
                    return redirect("billing:desk")
                shift = CashShift.objects.create(
                    cashier=actor,
                    opening_cash=opening_cash,
                    note=note,
                    status=CashShift.Status.OPEN,
                )
                messages.success(request, f"Kassa smenasi #{shift.pk} ochildi.")
            except InvalidOperation:
                messages.error(request, "Boshlang‘ich naqd summani to‘g‘ri kiriting.")
            return redirect("billing:desk")

        elif action == "close_shift":
            if not open_shift:
                messages.error(request, "Yopish uchun ochiq smena topilmadi.")
                return redirect("billing:desk")

            declared_raw = request.POST.get("closing_cash_declared", "").strip().replace(",", ".")
            try:
                declared = Decimal(declared_raw)
                if declared < Decimal("0.00"):
                    raise InvalidOperation
                open_shift.closing_cash_declared = declared
                open_shift.closed_at = timezone.now()
                open_shift.status = CashShift.Status.CLOSED
                open_shift.save(update_fields=["closing_cash_declared", "closed_at", "status"])
                messages.success(
                    request,
                    f"Smena #{open_shift.pk} yopildi. Farq: {open_shift.cash_difference:,.0f} so‘m.",
                )
            except InvalidOperation:
                messages.error(request, "Sanalgan naqd summani to‘g‘ri kiriting.")
            return redirect("billing:desk")

        elif action == "take_payment":
            order_id = request.POST.get("order_id")
            method = request.POST.get("method", Payment.Method.CASH)
            amount_raw = request.POST.get("amount", "").strip().replace(",", ".")
            payer_label = request.POST.get("payer_label", "").strip()
            transaction_ref = request.POST.get("transaction_ref", "").strip()
            is_refund = request.POST.get("is_refund") == "on"

            order = get_object_or_404(Order, pk=order_id)
            try:
                amount = Decimal(amount_raw)
                payment = Payment(
                    order=order,
                    shift=open_shift,
                    cashier=request.user if request.user.is_authenticated else None,
                    method=method,
                    amount=amount,
                    payer_label=payer_label,
                    transaction_ref=transaction_ref,
                    is_refund=is_refund,
                )
                payment.save()
                if is_refund:
                    messages.warning(request, f"{amount:,.0f} so‘m qaytarildi ({order.number}).")
                else:
                    messages.success(request, f"{amount:,.0f} so‘m to‘lov qabul qilindi ({order.number}).")
            except (InvalidOperation, ValidationError) as exc:
                if isinstance(exc, ValidationError):
                    msg = "; ".join(exc.messages)
                else:
                    msg = "To‘lov summasini to‘g‘ri kiriting."
                messages.error(request, msg)

            return redirect("billing:desk")

    unpaid_orders = (
        Order.objects.exclude(payment_status=Order.PaymentStatus.PAID)
        .exclude(status=Order.Status.CANCELLED)
        .select_related("table", "table__zone")
        .order_by("-created_at")
    )
    recent_payments = Payment.objects.select_related("order", "order__table", "shift").order_by("-created_at")[:15]
    recent_shifts = CashShift.objects.select_related("cashier").order_by("-opened_at")[:8]

    context = {
        "active_nav": "billing",
        "open_shift": open_shift,
        "payment_methods": Payment.Method.choices,
        "unpaid_orders": unpaid_orders,
        "recent_payments": recent_payments,
        "recent_shifts": recent_shifts,
    }
    return render(request, "billing/desk.html", context)