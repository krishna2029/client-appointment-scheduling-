from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import TruncWeek
from django.utils import timezone

from scheduling.models import Appointment
from scheduling.services import visible_booked_appointments_for
from scheduling.time_boundaries import local_midnight


Status = Appointment.Status
NO_SHOW_OUTCOMES = (Status.NO_SHOW, Status.CHECKED_IN, Status.COMPLETED)


def dashboard_report(actor, *, now=None):
    now = timezone.now() if now is None else now
    clinic_timezone = timezone.get_current_timezone()
    today = timezone.localdate(now, clinic_timezone)
    monday = today - timedelta(days=today.weekday())
    next_week = monday + timedelta(weeks=1)
    first_week = monday - timedelta(weeks=7)
    week_start = local_midnight(monday)
    week_end = local_midnight(next_week)

    bookings = visible_booked_appointments_for(actor)
    active = Q(is_archived=False)
    in_week = Q(starts_at__gte=week_start, starts_at__lt=week_end)
    kpis = bookings.aggregate(
        today=Count('pk', filter=active & Q(
            starts_at__gte=local_midnight(today), starts_at__lt=local_midnight(today + timedelta(days=1)),
        )),
        checked_in=Count('patient_id', distinct=True, filter=active & Q(status=Status.CHECKED_IN)),
        no_shows=Count('pk', filter=in_week & Q(status=Status.NO_SHOW)),
        upcoming=Count('pk', filter=active & Q(status=Status.CONFIRMED, starts_at__gt=now)),
    )

    current_week = bookings.filter(in_week)
    provider_counts = current_week.values('provider_id', 'provider__first_name', 'provider__last_name', 'provider__email').annotate(
        total=Count('pk'),
    ).order_by('-total', 'provider_id')
    by_provider = [
        (f"{row['provider__first_name']} {row['provider__last_name']}".strip() or row['provider__email'], row['total'])
        for row in provider_counts
    ]
    status_counts = {
        row['status']: row['total']
        for row in current_week.values('status').annotate(total=Count('pk')).order_by()
    }
    by_status = [(label, status_counts[status]) for status, label in Status.choices if status in status_counts]

    weekly_outcomes = (
        bookings.filter(starts_at__gte=local_midnight(first_week), starts_at__lt=week_end, status__in=NO_SHOW_OUTCOMES)
        .annotate(week=TruncWeek('starts_at', tzinfo=clinic_timezone))
        .values('week')
        .annotate(eligible=Count('pk'), no_shows=Count('pk', filter=Q(status=Status.NO_SHOW)))
        .order_by()
    )
    rates = {row['week'].date(): round(100 * row['no_shows'] / row['eligible'], 1) for row in weekly_outcomes}
    weeks = [first_week + timedelta(weeks=offset) for offset in range(8)]
    weekly_rates = [(week, rates.get(week)) for week in weeks]
    charts = {
        'providers': by_provider,
        'statuses': by_status,
        'weekly': [(week.isoformat(), rate) for week, rate in weekly_rates],
    }
    return {
        'kpis': kpis, 'today': today, 'week_start': monday, 'week_end': next_week - timedelta(days=1),
        'clinic_timezone': timezone.get_current_timezone_name(), 'by_provider': by_provider, 'by_status': by_status,
        'weekly_rates': weekly_rates, 'has_outcomes': bool(rates), 'charts': charts,
    }
