from datetime import UTC, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import User

from .models import Appointment


def availability_for(actor):
    slots = Appointment.objects.filter(status=Appointment.Status.AVAILABLE)
    if actor.role == User.Role.FRONT_DESK:
        return slots
    if actor.role == User.Role.PROVIDER:
        return slots.filter(provider=actor)
    raise PermissionDenied


def validate_time_range(starts_at, duration_minutes):
    if timezone.is_naive(starts_at):
        raise ValidationError('Enter a start time with a time zone.')
    if not 1 <= duration_minutes <= Appointment.MAX_DURATION_MINUTES:
        raise ValidationError('Enter a positive duration within the supported range.')
    try:
        return starts_at.astimezone(UTC) + timedelta(minutes=duration_minutes)
    except OverflowError as error:
        raise ValidationError('The slot end falls outside the supported date range.') from error


def validate_no_overlap(*, provider_id, starts_at, ends_at, exclude_id=None):
    """Check capacity while holding the scheduling transaction and provider lock."""
    reserves_time = Q(status=Appointment.Status.AVAILABLE, is_archived=False) | Q(status__in=(
        Appointment.Status.REQUESTED, Appointment.Status.CONFIRMED, Appointment.Status.CHECKED_IN,
    ))
    candidates = Appointment.objects.filter(reserves_time, provider_id=provider_id, starts_at__lt=ends_at)
    if exclude_id is not None:
        candidates = candidates.exclude(pk=exclude_id)
    starts_at = starts_at.astimezone(UTC)
    for appointment in candidates.only('starts_at', 'duration_minutes').iterator():
        if appointment.ends_at > starts_at:
            raise ValidationError('This time overlaps another slot or active booking for this provider.')


def lock_providers(*provider_ids):
    """Inside an atomic write, lock provider rows in a consistent order before appointment rows."""
    return {
        user.pk: user
        for user in User.objects.select_for_update().filter(pk__in=provider_ids).order_by('pk')
    }


def _lock_availability(actor, slot_id, new_provider_id=None):
    slots = availability_for(actor)
    original = get_object_or_404(slots.only('provider_id'), pk=slot_id)
    provider_ids = [original.provider_id]
    if new_provider_id is not None:
        provider_ids.append(new_provider_id)
    providers = lock_providers(*provider_ids)
    slot = get_object_or_404(slots.select_for_update(), pk=slot_id)
    if slot.provider_id != original.provider_id:
        raise ValidationError('The provider changed while you were editing. Reload the slot and try again.')
    return slot, providers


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
        slot, providers = _lock_availability(actor, slot_id, new_provider_id=provider_id)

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
    slot, providers = _lock_availability(actor, slot_id)
    if slot.is_archived == archived:
        return slot
    if not archived:
        _require_provider(providers, slot.provider_id)
        ends_at = validate_time_range(slot.starts_at, slot.duration_minutes)
        validate_no_overlap(provider_id=slot.provider_id, starts_at=slot.starts_at, ends_at=ends_at)
    slot.is_archived = archived
    slot.save(update_fields=['is_archived', 'updated_at'])
    return slot
