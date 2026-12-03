from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Prefetch, Value
from django.db.models.functions import Coalesce, Concat, Lower, NullIf, Trim
from django.http import QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from accounts.models import User
from accounts.permissions import role_required

from .forms import AppointmentListFilterForm, AppointmentStatusForm, BookingForm, ReassignmentForm, SupportingProviderForm
from .models import Appointment, SupportingProvider, VisitNote
from .services import (
    appointments_for, available_status_actions, book_appointment, booked_appointments_for, can_reassign,
    can_write_visit_notes, change_appointment_status, reassign_appointment, set_booking_archived,
    visible_booked_appointments_for,
)
from .timeline import appointment_timeline


Status = Appointment.Status
ACTION_LABELS = {
    Status.CONFIRMED: 'Confirm',
    Status.CHECKED_IN: 'Check in',
    Status.COMPLETED: 'Complete',
    Status.NO_SHOW: 'Mark no-show',
}
PROVIDER_DISPLAY_NAME = Lower(Coalesce(
    NullIf(Trim(Concat('provider__first_name', Value(' '), 'provider__last_name')), Value('')),
    'provider__email',
))
APPOINTMENT_SORTS = {
    'date': 'starts_at',
    '-date': '-starts_at',
    'status': 'status',
    '-status': '-status',
    'provider': PROVIDER_DISPLAY_NAME.asc(),
    '-provider': PROVIDER_DISPLAY_NAME.desc(),
}


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_safe
def appointment_list(request):
    archived = request.GET.get('archived') == '1'
    appointments = visible_booked_appointments_for(request.user).filter(is_archived=archived)
    providers = User.objects.filter(pk__in=appointments.values('provider_id')).order_by('first_name', 'last_name', 'email')
    filter_form = AppointmentListFilterForm(request.GET, providers=providers)
    query_params = QueryDict(mutable=True)
    has_filters = False
    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        has_filters = any(filters[field] for field in ('q', 'provider', 'status', 'start_date', 'end_date'))
        if filters['q']:
            appointments = appointments.filter(patient__name__icontains=filters['q'])
        if filters['provider']:
            appointments = appointments.filter(provider=filters['provider'])
        if filters['status']:
            appointments = appointments.filter(status=filters['status'])
        if filters.get('start_at') is not None:
            appointments = appointments.filter(starts_at__gte=filters['start_at'])
        if filters.get('before_at') is not None:
            appointments = appointments.filter(starts_at__lt=filters['before_at'])
        for field in filter_form.fields:
            if request.GET.get(field):
                query_params[field] = request.GET[field]
        ordering = APPOINTMENT_SORTS[filters['sort'] or 'date']
        appointments = appointments.order_by(ordering, 'pk').select_related('patient', 'provider')
    else:
        appointments = appointments.none()

    page_obj = Paginator(appointments, 20).get_page(request.GET.get('page'))
    return render(request, 'scheduling/appointment_list.html', {
        'appointments': page_obj.object_list, 'archived': archived, 'filter_form': filter_form,
        'page_obj': page_obj, 'query_params': query_params, 'has_filters': has_filters,
    })


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_safe
def appointment_detail(request, pk):
    appointments = visible_booked_appointments_for(request.user).select_related('patient', 'provider').prefetch_related(
        Prefetch('supporting_assignments', queryset=SupportingProvider.objects.select_related('provider').order_by('assigned_at', 'pk')),
        Prefetch('visit_notes', queryset=VisitNote.objects.select_related('author')),
    )
    appointment = get_object_or_404(appointments, pk=pk)
    actions = available_status_actions(appointment, request.user)
    at_front_desk = request.user.role == User.Role.FRONT_DESK
    reassign_form = None
    if at_front_desk and can_reassign(appointment):
        reassign_form = ReassignmentForm(appointment=appointment, auto_id='reassign_%s')
    return render(request, 'scheduling/appointment_detail.html', {
        'appointment': appointment,
        'status_actions': [(status, ACTION_LABELS[status]) for status in actions if status in ACTION_LABELS],
        'can_cancel': Status.CANCELLED in actions,
        'at_front_desk': at_front_desk,
        'reassign_form': reassign_form,
        'supporting_form': SupportingProviderForm(appointment=appointment, auto_id='support_%s') if at_front_desk else None,
        'can_write_notes': can_write_visit_notes(request.user, appointment),
        'timeline': appointment_timeline(appointment),
    })


@role_required(User.Role.FRONT_DESK)
@require_http_methods(['GET', 'HEAD', 'POST'])
def appointment_book(request, pk):
    slot = get_object_or_404(Appointment.objects.select_related('provider'), pk=pk)
    form = BookingForm(
        request.POST if request.method == 'POST' else None,
        initial={'patient': request.GET.get('patient')},
    )
    if form.is_valid():
        try:
            appointment = book_appointment(actor=request.user, appointment_id=pk, patient_id=form.cleaned_data['patient'].pk)
        except ValidationError as error:
            form.add_error(None, error)
            slot.refresh_from_db()
        else:
            messages.success(request, 'Patient booked. The appointment is now requested.')
            return redirect('scheduling:appointment_detail', pk=appointment.pk)
    return render(request, 'scheduling/appointment_book.html', {'form': form, 'slot': slot})


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_POST
def appointment_status(request, pk):
    appointment = get_object_or_404(appointments_for(request.user), pk=pk)
    form = AppointmentStatusForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Choose a valid appointment status.')
    else:
        try:
            appointment = change_appointment_status(
                actor=request.user, appointment_id=pk, target=form.cleaned_data['status'],
                cancellation_reason=form.cleaned_data['cancellation_reason'],
            )
        except ValidationError as error:
            messages.error(request, error.messages[0])
            appointment.refresh_from_db()
        else:
            messages.success(request, f'Appointment marked {appointment.get_status_display().lower()}.')
    detail = 'availability_detail' if appointment.status == Status.AVAILABLE else 'appointment_detail'
    return redirect(f'scheduling:{detail}', pk=pk)


@role_required(User.Role.FRONT_DESK)
@require_POST
def appointment_reassign(request, pk):
    appointment = get_object_or_404(booked_appointments_for(request.user), pk=pk)
    form = ReassignmentForm(request.POST, appointment=appointment)
    if not form.is_valid():
        messages.error(request, 'Choose a different account with the Provider role.')
    else:
        try:
            reassign_appointment(actor=request.user, appointment_id=pk, provider_id=form.cleaned_data['provider'].pk)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, 'Appointment reassigned.')
    return redirect('scheduling:appointment_detail', pk=pk)


@role_required(User.Role.FRONT_DESK)
@require_POST
def appointment_archive(request, pk):
    return _set_archive(request, pk, archived=True)


@role_required(User.Role.FRONT_DESK)
@require_POST
def appointment_restore(request, pk):
    return _set_archive(request, pk, archived=False)


def _set_archive(request, pk, *, archived):
    try:
        set_booking_archived(actor=request.user, appointment_id=pk, archived=archived)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    else:
        messages.success(request, 'Appointment archived.' if archived else 'Appointment restored.')
    return redirect('scheduling:appointment_detail', pk=pk)
