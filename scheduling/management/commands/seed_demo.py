import os
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from scheduling.models import Appointment, Patient
from scheduling.services import (
    AvailabilityConflict, add_supporting_provider, book_appointment,
    change_appointment_status, save_availability, save_visit_note,
)
from scheduling.time_boundaries import local_midnight


Status = Appointment.Status
SCHEDULE_DEMO_PROVIDER = 'demo-provider-morgan@example.com'


DEMO_ACCOUNTS = (
    ('demo-desk@example.com', 'Jordan', 'Reed', User.Role.FRONT_DESK),
    ('demo-provider-avery@example.com', 'Avery', 'Morgan', User.Role.PROVIDER),
    ('demo-provider-riley@example.com', 'Riley', 'Chen', User.Role.PROVIDER),
    (SCHEDULE_DEMO_PROVIDER, 'Morgan', 'Patel', User.Role.PROVIDER),
)

DEMO_PATIENTS = (
    ('demo-patient-casey@example.com', 'Casey Bell', '+1 202-555-0101'),
    ('demo-patient-ellis@example.com', 'Ellis Park', '+1 202-555-0102'),
    ('demo-patient-sam@example.com', 'Sam River', '+1 202-555-0103'),
)


def create_demo_schedule(desk, providers, patients):
    now = timezone.now()
    today = timezone.localdate(now)
    week_start = today - timedelta(days=today.weekday())
    avery, riley, morgan = providers
    casey, ellis, sam = patients

    def create_slot(provider, starts_at):
        return save_availability(
            actor=desk, provider_id=provider.pk, starts_at=starts_at, duration_minutes=30,
        )

    def book(provider, patient, starts_at, *statuses):
        slot = create_slot(provider, starts_at)
        book_appointment(actor=desk, appointment_id=slot.pk, patient_id=patient.pk)
        for status in statuses:
            change_appointment_status(
                actor=desk if status in (Status.CONFIRMED, Status.CANCELLED) else provider,
                appointment_id=slot.pk, target=status,
                cancellation_reason='Demo patient requested a different date.' if status == Status.CANCELLED else '',
            )
        return slot

    for weeks_ago in range(7, 0, -1):
        starts_at = local_midnight(week_start - timedelta(weeks=weeks_ago)) + timedelta(hours=10)
        book(avery, casey, starts_at, Status.CONFIRMED, Status.CHECKED_IN, Status.COMPLETED)
        if weeks_ago % 3:
            book(riley, ellis, starts_at, Status.CONFIRMED, Status.NO_SHOW)
        if weeks_ago % 3 == 2:
            book(morgan, sam, starts_at, Status.CONFIRMED, Status.CHECKED_IN, Status.COMPLETED)

    completed = book(
        avery, casey, max(local_midnight(week_start), now - timedelta(minutes=30)),
        Status.CONFIRMED, Status.CHECKED_IN, Status.COMPLETED,
    )
    add_supporting_provider(actor=desk, appointment_id=completed.pk, provider_id=morgan.pk)
    save_visit_note(actor=avery, appointment_id=completed.pk, content='Synthetic visit: reviewed home exercises.')
    save_visit_note(actor=morgan, appointment_id=completed.pk, content='Synthetic visit: demonstrated a follow-up exercise.')
    book(riley, ellis, now - timedelta(minutes=15), Status.CONFIRMED, Status.CHECKED_IN)
    book(morgan, sam, now - timedelta(hours=1), Status.CONFIRMED, Status.NO_SHOW)
    book(avery, sam, now + timedelta(minutes=30))
    book(riley, casey, now + timedelta(hours=8))
    book(morgan, ellis, now + timedelta(hours=2), Status.CONFIRMED)
    book(avery, ellis, now + timedelta(hours=3), Status.CANCELLED)
    for index, provider in enumerate(providers):
        create_slot(provider, now + timedelta(hours=4 + index))


class Command(BaseCommand):
    help = 'Create synthetic demo accounts, patients and a sample schedule. Set CLINIC_DEMO_PASSWORD before running.'

    @transaction.atomic
    def handle(self, *args, **options):
        password = os.environ.get('CLINIC_DEMO_PASSWORD')
        if not password:
            raise CommandError('Set CLINIC_DEMO_PASSWORD to a demo-only password before running this command.')
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError(' '.join(error.messages)) from error

        accounts = []
        accounts_created = 0
        create_schedule = False
        for email, first_name, last_name, role in DEMO_ACCOUNTS:
            user, created = User.objects.select_for_update().get_or_create(
                email=email,
                defaults={'role': role, 'first_name': first_name, 'last_name': last_name,
                          'password': lambda: make_password(password)},
            )
            if user.role != role:
                raise CommandError(f'{email} already exists with a different role. Seed changes rolled back.')
            if user.is_staff or user.is_superuser or not user.is_active:
                raise CommandError(f'{email} must be an active, non-admin demo account.')
            accounts.append(user)
            accounts_created += created
            # The newly reserved third provider and the demo schedule commit together.
            if email == SCHEDULE_DEMO_PROVIDER:
                create_schedule = created

        patients = []
        patients_created = 0
        for email, name, phone in DEMO_PATIENTS:
            try:
                patient, created = Patient.objects.get_or_create(email=email, defaults={'name': name, 'phone': phone})
            except Patient.MultipleObjectsReturned:
                raise CommandError(f'Multiple patients use the reserved demo address {email}.') from None
            patients.append(patient)
            patients_created += created

        if create_schedule:
            try:
                create_demo_schedule(accounts[0], accounts[1:], patients)
            except AvailabilityConflict as error:
                raise CommandError('Demo schedule overlaps an existing slot. Seed changes rolled back.') from error
        schedule_result = 'Created sample schedule.' if create_schedule else 'Sample schedule already initialized.'
        self.stdout.write(self.style.SUCCESS(
            f'Created {accounts_created} demo accounts and {patients_created} demo patients. {schedule_result}',
        ))
