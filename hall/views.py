from datetime import datetime, time, timedelta
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from .models import DiningTable, Reservation, Zone


def hall_overview(request):
    today = timezone.localdate()
    selected_date_str = request.GET.get("date", "").strip()
    selected_date = today
    if selected_date_str:
        try:
            selected_date = datetime.fromisoformat(selected_date_str).date()
        except ValueError:
            selected_date = today

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create_reservation":
            table_id = request.POST.get("table")
            guest_name = request.POST.get("guest_name", "").strip()
            guest_phone = request.POST.get("guest_phone", "").strip()
            guests_count_raw = request.POST.get("guests_count", "2").strip()
            duration_raw = request.POST.get("duration_minutes", "120").strip()
            note = request.POST.get("note", "").strip()

            # Kalendar/kalkulyator uslubi: res_date + res_time, yoki fallback reservation_start
            res_date_str = request.POST.get("res_date", "").strip()
            res_time_str = request.POST.get("res_time", "").strip()
            start_raw = request.POST.get("reservation_start", "").strip()

            start_dt = None
            if res_date_str and res_time_str:
                try:
                    d_part = datetime.fromisoformat(res_date_str).date()
                    t_part = time.fromisoformat(res_time_str)
                    naive_dt = datetime.combine(d_part, t_part)
                    start_dt = timezone.make_aware(naive_dt, timezone.get_current_timezone())
                except ValueError:
                    start_dt = None
            elif start_raw:
                parsed = parse_datetime(start_raw)
                if parsed:
                    start_dt = (
                        timezone.make_aware(parsed, timezone.get_current_timezone())
                        if timezone.is_naive(parsed)
                        else parsed
                    )

            if not start_dt:
                messages.error(request, "Sana va kelish soatini to‘g‘ri tanlang.")
                return redirect("hall:overview")

            try:
                guests_count = int(guests_count_raw)
                duration_minutes = int(duration_raw)
                table = DiningTable.objects.get(pk=table_id)
                reservation = Reservation(
                    table=table,
                    guest_name=guest_name,
                    guest_phone=guest_phone,
                    guests_count=guests_count,
                    reservation_start=start_dt,
                    duration_minutes=duration_minutes,
                    note=note,
                    status=Reservation.Status.CONFIRMED,
                )
                reservation.save()
                messages.success(
                    request,
                    f"Bron yaratildi: {reservation.code} · Stol №{table.number} ({start_dt.strftime('%d.%m %H:%M')} + {duration_minutes} daq).",
                )
            except DiningTable.DoesNotExist:
                messages.error(request, "Tanlangan stol topilmadi.")
            except (ValueError, ValidationError) as exc:
                if isinstance(exc, ValidationError):
                    msg = (
                        "; ".join(err for errs in exc.message_dict.values() for err in errs)
                        if hasattr(exc, "message_dict")
                        else "; ".join(exc.messages)
                    )
                else:
                    msg = "Son qiymatlarini to‘g‘ri kiriting."
                messages.error(request, msg)

            target_day = start_dt.date().isoformat()
            return redirect(f"/hall/?date={target_day}")

    zones = Zone.objects.filter(is_active=True).prefetch_related("tables")
    tables = list(DiningTable.objects.filter(is_active=True).select_related("zone"))
    day_reservations = list(
        Reservation.objects.filter(reservation_start__date=selected_date)
        .exclude(status=Reservation.Status.CANCELLED)
        .select_related("table", "table__zone")
        .order_by("reservation_start")
    )

    reserved_guests_day = sum(r.guests_count for r in day_reservations)
    total_seats = sum(t.seats for t in tables)

    # Kunlik soat kesimlari (10:00 - 22:00 har 2 soatda)
    slots = []
    for hour in range(10, 23, 2):
        slot_start = timezone.make_aware(
            datetime.combine(selected_date, time(hour, 0)),
            timezone.get_current_timezone(),
        )
        slot_end = slot_start + timedelta(hours=2)
        busy_count = sum(
            1
            for r in day_reservations
            if r.reservation_start < slot_end and (r.reservation_end or (r.reservation_start + timedelta(minutes=r.duration_minutes))) > slot_start
        )
        slots.append(
            {
                "label": f"{hour:02d}:00",
                "busy_count": busy_count,
                "free_tables": max(len(tables) - busy_count, 0),
            }
        )

    context = {
        "active_nav": "hall",
        "selected_date": selected_date.isoformat(),
        "zones": zones,
        "tables": tables,
        "total_seats": total_seats,
        "reserved_guests_day": reserved_guests_day,
        "reservations": day_reservations,
        "slots": slots,
    }
    return render(request, "hall/overview.html", context)