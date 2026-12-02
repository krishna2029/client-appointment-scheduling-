from datetime import UTC, timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class Patient(models.Model):
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class AppointmentStatus(models.TextChoices):
    AVAILABLE = 'AVAILABLE', 'Available'
    REQUESTED = 'REQUESTED', 'Requested'
    CONFIRMED = 'CONFIRMED', 'Confirmed'
    CHECKED_IN = 'CHECKED_IN', 'Checked in'
    COMPLETED = 'COMPLETED', 'Completed'
    NO_SHOW = 'NO_SHOW', 'No show'
    CANCELLED = 'CANCELLED', 'Cancelled'


class Appointment(models.Model):
    Status = AppointmentStatus
    MAX_DURATION_MINUTES = 2_147_483_647

    provider = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, db_index=False)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, null=True, blank=True)
    supporting_providers = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through='SupportingProvider', related_name='supported_appointments', blank=True,
    )
    starts_at = models.DateTimeField()
    duration_minutes = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE)
    is_archived = models.BooleanField(default=False)
    cancellation_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(duration_minutes__gt=0), name='appt_duration_positive',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status=AppointmentStatus.AVAILABLE, patient__isnull=True)
                    | (
                        models.Q(status__in=AppointmentStatus.values, patient__isnull=False)
                        & ~models.Q(status=AppointmentStatus.AVAILABLE)
                    )
                ),
                name='appt_status_matches_patient',
            ),
        ]
        indexes = [
            models.Index(fields=['provider', 'starts_at'], name='appt_provider_start_idx'),
            models.Index(fields=['status', 'starts_at'], name='appt_status_start_idx'),
        ]

    @property
    def ends_at(self):
        return self.starts_at.astimezone(UTC) + timedelta(minutes=self.duration_minutes)


class SupportingProvider(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.PROTECT, related_name='supporting_assignments')
    provider = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['appointment', 'provider'], name='unique_appointment_supporter'),
        ]


class VisitNote(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.PROTECT, related_name='visit_notes')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at', 'pk']


class AppointmentEvent(models.Model):
    class Type(models.TextChoices):
        STATUS_CHANGED = 'STATUS_CHANGED', 'Status changed'
        PROVIDER_REASSIGNED = 'PROVIDER_REASSIGNED', 'Provider reassigned'
        ARCHIVE_CHANGED = 'ARCHIVE_CHANGED', 'Archive changed'
        SUPPORTING_PROVIDER_ADDED = 'SUPPORTING_PROVIDER_ADDED', 'Supporting provider added'
        SUPPORTING_PROVIDER_REMOVED = 'SUPPORTING_PROVIDER_REMOVED', 'Supporting provider removed'
        VISIT_NOTE_ADDED = 'VISIT_NOTE_ADDED', 'Visit note added'
        VISIT_NOTE_UPDATED = 'VISIT_NOTE_UPDATED', 'Visit note updated'

    appointment = models.ForeignKey(Appointment, on_delete=models.PROTECT, related_name='events')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    event_type = models.CharField(max_length=40, choices=Type.choices)
    old_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['appointment', 'created_at'], name='appt_event_appt_time_idx')]


class AlertDismissal(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    dismissed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['appointment', 'user'], name='unique_appointment_alert_dismissal'),
        ]
