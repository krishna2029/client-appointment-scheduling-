from datetime import UTC, timedelta

from django.conf import settings
from django.db import models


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
