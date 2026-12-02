from datetime import timedelta

from django.db.models import DateTimeField, DurationField, ExpressionWrapper, F, IntegerField
from django.db.models.functions import Cast
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from accounts.models import User
from accounts.permissions import role_required

from .forms import CalendarRangeForm
from .models import Appointment
from .services import availability_for, visible_booked_appointments_for


Status = Appointment.Status
EVENT_COLORS = {
    Status.AVAILABLE: '#047857',
    Status.REQUESTED: '#92400e',
    Status.CONFIRMED: '#1d4ed8',
    Status.CHECKED_IN: '#0e7490',
    Status.COMPLETED: '#5b21b6',
    Status.NO_SHOW: '#b91c1c',
    Status.CANCELLED: '#475569',
}


def _calendar_schedule(actor):
    return (availability_for(actor) | visible_booked_appointments_for(actor)).filter(is_archived=False)


def _calendar_providers(schedule):
    return User.objects.filter(pk__in=schedule.values('provider_id')).order_by('first_name', 'last_name', 'email')


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_safe
def schedule_calendar(request):
    schedule = _calendar_schedule(request.user)
    return render(request, 'scheduling/schedule_calendar.html', {
        'providers': _calendar_providers(schedule), 'clinic_timezone': timezone.get_current_timezone_name(),
        'legend': [(label, EVENT_COLORS[status]) for status, label in Status.choices],
    })


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_safe
@never_cache
def schedule_calendar_events(request):
    schedule = _calendar_schedule(request.user)
    form = CalendarRangeForm(request.GET, providers=_calendar_providers(schedule))
    if not form.is_valid():
        return JsonResponse({'errors': form.errors.get_json_data()}, status=400)

    dates = form.cleaned_data
    if dates['provider']:
        schedule = schedule.filter(provider=dates['provider'])
    # SQLite's duration arithmetic accepts IntegerField operands, including an explicit cast from PositiveIntegerField.
    duration = ExpressionWrapper(Cast('duration_minutes', IntegerField()) * timedelta(minutes=1), output_field=DurationField())
    schedule = schedule.alias(end_at=ExpressionWrapper(F('starts_at') + duration, output_field=DateTimeField()))
    schedule = schedule.filter(starts_at__lt=dates['end'], end_at__gt=dates['start'])
    schedule = schedule.select_related('patient', 'provider').order_by('starts_at', 'pk')

    events = []
    for appointment in schedule.iterator():
        if appointment.status == Status.AVAILABLE:
            name = appointment.provider.get_full_name() or appointment.provider.email
            route = 'scheduling:availability_detail'
        else:
            name = appointment.patient.name
            route = 'scheduling:appointment_detail'
        events.append({
            'id': appointment.pk,
            'title': f'{appointment.get_status_display()} · {name}',
            'start': timezone.localtime(appointment.starts_at).isoformat(),
            'end': timezone.localtime(appointment.ends_at).isoformat(),
            'url': reverse(route, args=[appointment.pk]),
            'color': EVENT_COLORS[appointment.status],
        })
    return JsonResponse(events, safe=False)
