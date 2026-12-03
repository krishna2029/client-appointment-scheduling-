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
SCHEDULE_DEMO_PROVIDER = 'demo-provider-neha.patel@example.com'


DEMO_ACCOUNTS = (
    ('demo-desk@example.com', 'Jordan', 'Reed', User.Role.FRONT_DESK, None),
    ('demo-provider-ananya.rao@example.com', 'Ananya', 'Rao', User.Role.PROVIDER,
     ('demo-provider-avery@example.com', 'Avery', 'Morgan')),
    ('demo-provider-arjun.mehta@example.com', 'Arjun', 'Mehta', User.Role.PROVIDER,
     ('demo-provider-riley@example.com', 'Riley', 'Chen')),
    (SCHEDULE_DEMO_PROVIDER, 'Neha', 'Patel', User.Role.PROVIDER,
     ('demo-provider-morgan@example.com', 'Morgan', 'Patel')),
)

DEMO_PATIENTS = (
    ('demo-patient-priya.sharma@example.com', 'Priya Sharma', '+1 202-555-0101',
     ('demo-patient-casey@example.com', 'Casey Bell')),
    ('demo-patient-rohan.iyer@example.com', 'Rohan Iyer', '+1 202-555-0102',
     ('demo-patient-ellis@example.com', 'Ellis Park')),
    ('demo-patient-meera.singh@example.com', 'Meera Singh', '+1 202-555-0103',
     ('demo-patient-sam@example.com', 'Sam River')),
)


def find_previous_demo_record(model, old_email, email):
    records = list(model.objects.select_for_update().filter(email__in=(old_email, email))[:2])
    if len(records) > 1:
        raise CommandError(f'Multiple records match the reserved demo addresses {old_email} and {email}.')
    return records[0] if records and records[0].email == old_email else None


def create_demo_schedule(desk, providers, patients):
    now = timezone.now()
    today = timezone.localdate(now)
    week_start = today - timedelta(days=today.weekday())
    ananya, arjun, neha = providers
    priya, rohan, meera = patients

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
        book(ananya, priya, starts_at, Status.CONFIRMED, Status.CHECKED_IN, Status.COMPLETED)
        if weeks_ago % 3:
            book(arjun, rohan, starts_at, Status.CONFIRMED, Status.NO_SHOW)
        if weeks_ago % 3 == 2:
            book(neha, meera, starts_at, Status.CONFIRMED, Status.CHECKED_IN, Status.COMPLETED)

    completed = book(
        ananya, priya, max(local_midnight(week_start), now - timedelta(minutes=30)),
        Status.CONFIRMED, Status.CHECKED_IN, Status.COMPLETED,
    )
    add_supporting_provider(actor=desk, appointment_id=completed.pk, provider_id=neha.pk)
    save_visit_note(actor=ananya, appointment_id=completed.pk, content='Synthetic visit: reviewed home exercises.')
    save_visit_note(actor=neha, appointment_id=completed.pk, content='Synthetic visit: demonstrated a follow-up exercise.')
    book(arjun, rohan, now - timedelta(minutes=15), Status.CONFIRMED, Status.CHECKED_IN)
    book(neha, meera, now - timedelta(hours=1), Status.CONFIRMED, Status.NO_SHOW)
    book(ananya, meera, now + timedelta(minutes=30))
    book(arjun, priya, now + timedelta(hours=8))
    book(neha, rohan, now + timedelta(hours=2), Status.CONFIRMED)
    book(ananya, rohan, now + timedelta(hours=3), Status.CANCELLED)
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
        for email, first_name, last_name, role, previous in DEMO_ACCOUNTS:
            legacy_user = find_previous_demo_record(User, previous[0], email) if previous else None
            if legacy_user is not None:
                user, created = legacy_user, False
            else:
                user, created = User.objects.select_for_update().get_or_create(
                    email=email,
                    defaults={'role': role, 'first_name': first_name, 'last_name': last_name,
                              'password': lambda: make_password(password)},
                )
            if user.role != role:
                raise CommandError(f'{email} already exists with a different role. Seed changes rolled back.')
            if user.is_staff or user.is_superuser or not user.is_active:
                raise CommandError(f'{email} must be an active, non-admin demo account.')
            if legacy_user is not None:
                user.email = email
                fields = ['email']
                if (user.first_name, user.last_name) == previous[1:]:
                    user.first_name, user.last_name = first_name, last_name
                    fields.extend(('first_name', 'last_name'))
                user.save(update_fields=fields)
            accounts.append(user)
            accounts_created += created
            # The newly reserved third provider and the demo schedule commit together.
            if email == SCHEDULE_DEMO_PROVIDER:
                create_schedule = created

        patients = []
        patients_created = 0
        for email, name, phone, previous in DEMO_PATIENTS:
            patient = find_previous_demo_record(Patient, previous[0], email)
            if patient is None:
                patient, created = Patient.objects.get_or_create(email=email, defaults={'name': name, 'phone': phone})
            else:
                created = False
                patient.email = email
                fields = ['email', 'updated_at']
                if patient.name == previous[1]:
                    patient.name = name
                    fields.append('name')
                patient.save(update_fields=fields)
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
