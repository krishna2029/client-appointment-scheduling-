from datetime import UTC, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import User

from .models import AlertDismissal, Appointment, AppointmentEvent, Patient, SupportingProvider, VisitNote
from .recurrence import MAX_GENERATION_SLOTS


Status = Appointment.Status
ALERT_FINAL_HOUR = timedelta(hours=1)
ACTIVE_BOOKING_STATUSES = (Status.REQUESTED, Status.CONFIRMED, Status.CHECKED_IN)
REASSIGNABLE_STATUSES = (Status.REQUESTED, Status.CONFIRMED)
BOOKED_TRANSITIONS = {
    Status.REQUESTED: (Status.CONFIRMED, Status.CANCELLED),
    Status.CONFIRMED: (Status.CHECKED_IN, Status.NO_SHOW, Status.CANCELLED),
    Status.CHECKED_IN: (Status.COMPLETED,),
}
PROVIDER_TARGETS = (Status.CHECKED_IN, Status.COMPLETED, Status.NO_SHOW)


class AvailabilityConflict(ValidationError):
    """An otherwise valid slot would overlap existing reserved time."""


def availability_for(actor):
    return appointments_for(actor).filter(status=Status.AVAILABLE)


def booked_appointments_for(actor):
    return appointments_for(actor).exclude(status=Status.AVAILABLE)


def visible_booked_appointments_for(actor):
    """Read access can include a supporting assignment without granting schedule changes."""
    booked = Appointment.objects.exclude(status=Status.AVAILABLE)
    if actor.role == User.Role.FRONT_DESK:
        return booked
    if actor.role == User.Role.PROVIDER:
        assigned = SupportingProvider.objects.filter(appointment_id=OuterRef('pk'), provider_id=actor.pk)
        return booked.filter(Q(provider=actor) | Exists(assigned))
    raise PermissionDenied


def appointments_for(actor):
    if actor.role == User.Role.FRONT_DESK:
        return Appointment.objects.all()
    if actor.role == User.Role.PROVIDER:
        return Appointment.objects.filter(provider=actor)
    raise PermissionDenied


def validate_time_range(starts_at, duration_minutes):
    if timezone.is_naive(starts_at):
        raise ValidationError('Enter a start time with a time zone.')
    if not 1 <= duration_minutes <= Appointment.MAX_DURATION_MINUTES:
        raise ValidationError('Enter a positive duration within the supported range.')
    try:
        ends_at = starts_at.astimezone(UTC) + timedelta(minutes=duration_minutes)
        # The end must also fit in the clinic timezone when Django renders it.
        timezone.localtime(ends_at)
    except OverflowError as error:
        raise ValidationError('The slot end falls outside the supported date range.') from error
    return ends_at


def validate_no_overlap(*, provider_id, starts_at, ends_at, exclude_id=None):
    """Check capacity while holding the scheduling transaction and provider lock."""
    reserves_time = Q(status=Status.AVAILABLE, is_archived=False) | Q(status__in=ACTIVE_BOOKING_STATUSES)
    candidates = Appointment.objects.filter(reserves_time, provider_id=provider_id, starts_at__lt=ends_at)
    if exclude_id is not None:
        candidates = candidates.exclude(pk=exclude_id)
    starts_at = starts_at.astimezone(UTC)
    for appointment in candidates.only('starts_at', 'duration_minutes').iterator():
        if appointment.ends_at > starts_at:
            raise AvailabilityConflict('This time overlaps another slot or active booking for this provider.')


def lock_providers(*provider_ids):
    """Inside an atomic write, lock provider rows in a consistent order before appointment rows."""
    return {
        user.pk: user
        for user in User.objects.select_for_update().filter(pk__in=provider_ids).order_by('pk')
    }


def _lock_appointment(appointments, appointment_id, new_provider_id=None):
    original = get_object_or_404(appointments.only('provider_id'), pk=appointment_id)
    provider_ids = [original.provider_id]
    if new_provider_id is not None:
        provider_ids.append(new_provider_id)
    providers = lock_providers(*provider_ids)
    appointment = get_object_or_404(appointments.select_for_update(), pk=appointment_id)
    if appointment.provider_id != original.provider_id:
        raise ValidationError('The provider changed during this request. Reload the schedule and try again.')
    return appointment, providers


def _require_provider(providers, provider_id):
    provider = providers.get(provider_id)
    if provider is None or provider.role != User.Role.PROVIDER:
        raise ValidationError('Choose an account with the Provider role.')


@transaction.atomic
def save_availability(*, actor, provider_id, starts_at, duration_minutes, slot_id=None):
    if actor.role != User.Role.FRONT_DESK and (actor.role != User.Role.PROVIDER or actor.pk != provider_id):
        raise PermissionDenied

    ends_at = validate_time_range(starts_at, duration_minutes)
    if slot_id is None:
        providers = lock_providers(provider_id)
        slot = Appointment()
    else:
        slot, providers = _lock_appointment(availability_for(actor), slot_id, new_provider_id=provider_id)

    _require_provider(providers, provider_id)
    if not slot.is_archived:
        validate_no_overlap(provider_id=provider_id, starts_at=starts_at, ends_at=ends_at, exclude_id=slot_id)
    slot.provider_id = provider_id
    slot.starts_at = starts_at
    slot.duration_minutes = duration_minutes
    slot.save()
    return slot


@transaction.atomic
def set_availability_archived(*, actor, slot_id, archived):
    slot, providers = _lock_appointment(availability_for(actor), slot_id)
    if slot.is_archived == archived:
        return slot
    if not archived:
        _require_provider(providers, slot.provider_id)
        _check_appointment_capacity(slot, provider_id=slot.provider_id)
    slot.is_archived = archived
    slot.save(update_fields=['is_archived', 'updated_at'])
    return slot


def _require_front_desk(actor):
    if actor.role != User.Role.FRONT_DESK:
        raise PermissionDenied


@transaction.atomic(durable=True)
def create_bulk_availability(*, actor, provider_id, starts, duration_minutes):
    _require_front_desk(actor)
    if len(starts) > MAX_GENERATION_SLOTS:
        raise ValidationError(f'Generate at most {MAX_GENERATION_SLOTS} complete slots per request.')
    providers = lock_providers(provider_id)
    _require_provider(providers, provider_id)

    created = []
    skipped = []
    for starts_at in starts:
        ends_at = validate_time_range(starts_at, duration_minutes)
        try:
            validate_no_overlap(provider_id=provider_id, starts_at=starts_at, ends_at=ends_at)
        except AvailabilityConflict as error:
            skipped.append((starts_at, error.messages[0]))
        else:
            created.append(Appointment.objects.create(
                provider_id=provider_id, starts_at=starts_at, duration_minutes=duration_minutes,
            ))
    return created, skipped


def _check_appointment_capacity(appointment, *, provider_id):
    ends_at = validate_time_range(appointment.starts_at, appointment.duration_minutes)
    validate_no_overlap(
        provider_id=provider_id, starts_at=appointment.starts_at, ends_at=ends_at, exclude_id=appointment.pk,
    )


def _record_event(appointment, actor, event_type, old_value, new_value):
    AppointmentEvent.objects.create(
        appointment=appointment, actor=actor, event_type=event_type, old_value=old_value, new_value=new_value,
    )


@transaction.atomic
def book_appointment(*, actor, appointment_id, patient_id):
    _require_front_desk(actor)
    appointment, providers = _lock_appointment(Appointment.objects.all(), appointment_id)
    if appointment.status != Status.AVAILABLE:
        raise ValidationError('This slot is already booked.')
    if appointment.is_archived:
        raise ValidationError('Restore this archived slot before booking it.')
    if not Patient.objects.filter(pk=patient_id).exists():
        raise ValidationError('Choose an existing patient.')
    _require_provider(providers, appointment.provider_id)
    _check_appointment_capacity(appointment, provider_id=appointment.provider_id)

    appointment.patient_id = patient_id
    appointment.status = Status.REQUESTED
    appointment.save(update_fields=['patient', 'status', 'updated_at'])
    _record_event(
        appointment, actor, AppointmentEvent.Type.STATUS_CHANGED,
        {'status': Status.AVAILABLE, 'patient_id': None}, {'status': Status.REQUESTED, 'patient_id': patient_id},
    )
    return appointment


def _can_target_status(actor, status):
    return actor.role == User.Role.FRONT_DESK or (
        actor.role == User.Role.PROVIDER and status in PROVIDER_TARGETS
    )


def available_status_actions(appointment, actor):
    if actor.role == User.Role.PROVIDER and appointment.provider_id != actor.pk:
        return []
    return [
        status for status in BOOKED_TRANSITIONS.get(appointment.status, ())
        if _can_target_status(actor, status) and (status != Status.NO_SHOW or timezone.now() > appointment.starts_at)
    ]


@transaction.atomic
def change_appointment_status(*, actor, appointment_id, target, cancellation_reason=''):
    if not _can_target_status(actor, target):
        raise PermissionDenied
    appointment, _ = _lock_appointment(appointments_for(actor), appointment_id)
    previous = Status(appointment.status)
    if previous == Status.AVAILABLE:
        raise ValidationError('Book this slot through the booking form before changing its status.')
    if target not in BOOKED_TRANSITIONS.get(previous, ()):
        if previous not in BOOKED_TRANSITIONS:
            raise ValidationError(f'{previous.label} is a terminal status. No further changes are allowed.')
        label = dict(Status.choices).get(target, target)
        raise ValidationError(f'Cannot change an appointment from {previous.label} to {label}.')
    if target == Status.NO_SHOW and timezone.now() <= appointment.starts_at:
        raise ValidationError('No-show can only be recorded after the scheduled start time.')

    new_value = {'status': target}
    if target == Status.CANCELLED:
        reason = cancellation_reason.strip()
        if not reason:
            raise ValidationError('Enter a cancellation reason.')
        appointment.cancellation_reason = reason
        new_value['cancellation_reason'] = reason

    appointment.status = target
    appointment.save(update_fields=['status', 'cancellation_reason', 'updated_at'])
    _record_event(appointment, actor, AppointmentEvent.Type.STATUS_CHANGED, {'status': previous}, new_value)
    return appointment


def can_reassign(appointment):
    return appointment.status in REASSIGNABLE_STATUSES and not appointment.is_archived


@transaction.atomic
def reassign_appointment(*, actor, appointment_id, provider_id):
    _require_front_desk(actor)
    appointment, providers = _lock_appointment(booked_appointments_for(actor), appointment_id, provider_id)
    if not can_reassign(appointment):
        raise ValidationError('Only non-archived requested or confirmed appointments can be reassigned.')
    _require_provider(providers, provider_id)
    if appointment.provider_id == provider_id:
        raise ValidationError('Choose a different provider.')
    if appointment.supporting_assignments.filter(provider_id=provider_id).exists():
        raise ValidationError('Remove this provider from the supporting team before reassigning the appointment to them.')
    _check_appointment_capacity(appointment, provider_id=provider_id)

    previous_provider_id = appointment.provider_id
    appointment.provider_id = provider_id
    appointment.save(update_fields=['provider', 'updated_at'])
    _record_event(
        appointment, actor, AppointmentEvent.Type.PROVIDER_REASSIGNED,
        {'provider_id': previous_provider_id}, {'provider_id': provider_id},
    )
    return appointment


@transaction.atomic
def set_booking_archived(*, actor, appointment_id, archived):
    _require_front_desk(actor)
    appointment, providers = _lock_appointment(booked_appointments_for(actor), appointment_id)
    if appointment.is_archived == archived:
        return appointment
    if not archived and appointment.status in ACTIVE_BOOKING_STATUSES:
        _require_provider(providers, appointment.provider_id)
        _check_appointment_capacity(appointment, provider_id=appointment.provider_id)

    previous = appointment.is_archived
    appointment.is_archived = archived
    appointment.save(update_fields=['is_archived', 'updated_at'])
    _record_event(
        appointment, actor, AppointmentEvent.Type.ARCHIVE_CHANGED,
        {'is_archived': previous}, {'is_archived': archived},
    )
    return appointment


@transaction.atomic
def add_supporting_provider(*, actor, appointment_id, provider_id):
    _require_front_desk(actor)
    appointment, providers = _lock_appointment(booked_appointments_for(actor), appointment_id, provider_id)
    _require_provider(providers, provider_id)
    if appointment.provider_id == provider_id:
        raise ValidationError('The scheduling provider cannot also be a supporting provider.')
    if appointment.supporting_assignments.filter(provider_id=provider_id).exists():
        raise ValidationError('This provider is already assigned to the supporting team.')

    assignment = SupportingProvider.objects.create(appointment=appointment, provider_id=provider_id)
    _record_event(
        appointment, actor, AppointmentEvent.Type.SUPPORTING_PROVIDER_ADDED, None,
        {'provider_id': provider_id, 'assigned_at': assignment.assigned_at.isoformat()},
    )


@transaction.atomic
def remove_supporting_provider(*, actor, appointment_id, provider_id):
    _require_front_desk(actor)
    appointment, _ = _lock_appointment(booked_appointments_for(actor), appointment_id)
    assignment = appointment.supporting_assignments.filter(provider_id=provider_id).first()
    if assignment is None:
        raise ValidationError('This provider is no longer assigned to the supporting team.')

    old_value = {'provider_id': provider_id, 'assigned_at': assignment.assigned_at.isoformat()}
    assignment.delete()
    _record_event(appointment, actor, AppointmentEvent.Type.SUPPORTING_PROVIDER_REMOVED, old_value, None)


def can_write_visit_notes(actor, appointment):
    return actor.role == User.Role.PROVIDER and not appointment.is_archived


def _note_metadata(note):
    return {
        'note_id': note.pk,
        'author_id': note.author_id,
        'created_at': note.created_at.isoformat(),
        'updated_at': note.updated_at.isoformat(),
    }


@transaction.atomic
def save_visit_note(*, actor, appointment_id, content, note_id=None):
    if actor.role != User.Role.PROVIDER:
        raise PermissionDenied
    appointment, _ = _lock_appointment(visible_booked_appointments_for(actor), appointment_id)
    if not can_write_visit_notes(actor, appointment):
        raise PermissionDenied('Visit notes on archived appointments are read-only.')
    content = content.strip()
    if not content:
        raise ValidationError('Enter a visit note.')

    if note_id is None:
        note = VisitNote.objects.create(appointment=appointment, author=actor, content=content)
        _record_event(appointment, actor, AppointmentEvent.Type.VISIT_NOTE_ADDED, None, _note_metadata(note))
    else:
        note = get_object_or_404(appointment.visit_notes, pk=note_id, author=actor)
        if note.content != content:
            old_value = _note_metadata(note)
            note.content = content
            note.save(update_fields=['content', 'updated_at'])
            _record_event(appointment, actor, AppointmentEvent.Type.VISIT_NOTE_UPDATED, old_value, _note_metadata(note))
    return note


def appointment_alerts_for(actor, *, now=None):
    _require_front_desk(actor)
    now = timezone.now() if now is None else now.astimezone(UTC)
    candidates = Appointment.objects.filter(
        status=Status.REQUESTED, starts_at__gt=now, starts_at__lte=now + timedelta(hours=24),
    )
    dismissals = AlertDismissal.objects.filter(appointment_id=OuterRef('pk'), user=actor, dismissed_at__lte=now)
    final_hour_dismissals = dismissals.filter(dismissed_at__gte=OuterRef('starts_at') - ALERT_FINAL_HOUR)
    threshold = now + ALERT_FINAL_HOUR
    return candidates.filter(
        (Q(starts_at__gt=threshold) & ~Exists(dismissals))
        | (Q(starts_at__lte=threshold) & ~Exists(final_hour_dismissals))
    )


@transaction.atomic
def dismiss_appointment_alert(*, actor, appointment_id):
    _require_front_desk(actor)
    _lock_appointment(Appointment.objects.filter(status=Status.REQUESTED), appointment_id)
    now = timezone.now()
    get_object_or_404(appointment_alerts_for(actor, now=now), pk=appointment_id)
    AlertDismissal.objects.update_or_create(
        appointment_id=appointment_id, user=actor, defaults={'dismissed_at': now},
    )
