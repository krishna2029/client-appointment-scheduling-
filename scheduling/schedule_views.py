import csv

from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from accounts.models import User
from accounts.permissions import role_required

from .forms import BulkAvailabilityForm, DailyScheduleForm
from .recurrence import MAX_GENERATION_DAYS, MAX_GENERATION_SLOTS
from .services import appointments_for, create_bulk_availability


@role_required(User.Role.FRONT_DESK)
@require_http_methods(['GET', 'HEAD', 'POST'])
def bulk_availability(request):
    form = BulkAvailabilityForm(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        data = form.cleaned_data
        provider = data['provider']
        try:
            created, skipped = create_bulk_availability(
                actor=request.user, provider_id=provider.pk, starts=data['starts'],
                duration_minutes=data['duration_minutes'],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            return render(request, 'scheduling/bulk_availability_result.html', {
                'provider': provider, 'candidate_count': len(data['starts']), 'created': created, 'skipped': skipped,
            })
    return render(request, 'scheduling/bulk_availability_form.html', {
        'form': form, 'max_days': MAX_GENERATION_DAYS, 'max_slots': MAX_GENERATION_SLOTS,
    })


def _spreadsheet_text(value):
    if value.startswith(('\t', '\r', '\n', '\0')) or value.lstrip().startswith(tuple('=+-@＝＋－＠')):
        return "'" + value
    return value


@role_required(User.Role.FRONT_DESK)
@require_safe
@never_cache
def daily_schedule_csv(request):
    form = DailyScheduleForm(request.GET or None, initial={'date': timezone.localdate()})
    if not form.is_valid():
        return render(request, 'scheduling/daily_schedule_csv.html', {'form': form})

    data = form.cleaned_data
    schedule_date = data['date'].isoformat()
    appointments = appointments_for(request.user).filter(
        is_archived=False, starts_at__gte=data['start_at'], starts_at__lt=data['before_at'],
    )
    if data['provider'] is not None:
        appointments = appointments.filter(provider=data['provider'])
    appointments = appointments.select_related('provider', 'patient').order_by('starts_at', 'pk')

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="schedule-{schedule_date}.csv"'
    writer = csv.writer(response, quoting=csv.QUOTE_ALL)
    writer.writerow(('Appointment ID', 'Schedule date', 'Start time', 'Duration (minutes)', 'Scheduling provider', 'Patient name', 'Status'))
    for appointment in appointments.iterator():
        starts_at = timezone.localtime(appointment.starts_at)
        provider = appointment.provider.get_full_name() or appointment.provider.email
        patient = appointment.patient.name if appointment.patient_id is not None else ''
        writer.writerow((
            appointment.pk, schedule_date, starts_at.strftime('%H:%M:%S'), appointment.duration_minutes,
            _spreadsheet_text(provider), _spreadsheet_text(patient), appointment.get_status_display(),
        ))
    return response
