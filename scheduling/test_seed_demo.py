from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from dashboard.analytics import dashboard_report

from .management.commands.seed_demo import DEMO_ACCOUNTS, SCHEDULE_DEMO_PROVIDER
from .models import Appointment, AppointmentEvent, Patient, SupportingProvider, VisitNote
from .services import appointment_alerts_for


class DemoSeedTests(TestCase):
    def seed(self):
        with patch.dict('os.environ', {'CLINIC_DEMO_PASSWORD': 'test-only-fixture-password'}):
            call_command('seed_demo', stdout=StringIO())

    def test_legacy_accounts_gain_schedule_and_rerun_preserves_changes(self):
        email, first_name, last_name, role, _ = DEMO_ACCOUNTS[0]
        desk = User.objects.create_user(email, 'old-demo-test-password', first_name=first_name, last_name=last_name, role=role)

        self.seed()
        self.assertEqual(User.objects.filter(role=User.Role.PROVIDER, is_staff=False, is_superuser=False).count(), 3)
        self.assertEqual(Patient.objects.count(), 3)
        self.assertEqual(set(Appointment.objects.values_list('status', flat=True)), set(Appointment.Status.values))
        report = dashboard_report(desk)
        self.assertEqual(len(report['weekly_rates']), 8)
        self.assertTrue(all(rate is not None for _, rate in report['weekly_rates']))
        now = timezone.now()
        starts = list(appointment_alerts_for(desk, now=now).order_by('starts_at').values_list('starts_at', flat=True))
        self.assertEqual(len(starts), 2)
        self.assertLess(starts[0], now + timedelta(hours=1))
        self.assertGreater(starts[1], now + timedelta(hours=1))

        assignment = SupportingProvider.objects.get()
        self.assertTrue(assignment.appointment.events.filter(
            event_type=AppointmentEvent.Type.SUPPORTING_PROVIDER_ADDED, actor=desk,
        ).exists())
        notes = VisitNote.objects.filter(appointment=assignment.appointment)
        self.assertEqual(notes.count(), 2)
        for note in notes:
            self.assertTrue(assignment.appointment.events.filter(
                event_type=AppointmentEvent.Type.VISIT_NOTE_ADDED, actor=note.author,
            ).exists())

        slot = Appointment.objects.filter(status=Appointment.Status.AVAILABLE).first()
        slot.is_archived = True
        slot.save(update_fields=['is_archived'])
        appointment_count = Appointment.objects.count()
        event_count = AppointmentEvent.objects.count()
        self.seed()
        self.assertEqual(Appointment.objects.count(), appointment_count)
        self.assertEqual(AppointmentEvent.objects.count(), event_count)
        slot.refresh_from_db()
        desk.refresh_from_db()
        self.assertTrue(slot.is_archived)
        self.assertTrue(desk.check_password('old-demo-test-password'))

    def test_collision_rolls_back_new_demo_data(self):
        provider = User.objects.create_user(DEMO_ACCOUNTS[1][0], role=User.Role.PROVIDER)
        Appointment.objects.create(
            provider=provider, starts_at=timezone.now() - timedelta(weeks=9), duration_minutes=100_800,
        )
        with self.assertRaisesMessage(CommandError, 'Demo schedule overlaps an existing slot'):
            self.seed()
        self.assertFalse(User.objects.filter(email=SCHEDULE_DEMO_PROVIDER).exists())
        self.assertFalse(Patient.objects.exists())
        self.assertEqual(Appointment.objects.count(), 1)
        self.assertFalse(AppointmentEvent.objects.exists())

    def test_existing_seed_localizes_profiles_without_replacing_records(self):
        self.seed()
        provider = User.objects.get(email=SCHEDULE_DEMO_PROVIDER)
        patient = Patient.objects.get(email='demo-patient-meera.singh@example.com')
        booking = Appointment.objects.filter(patient=patient, provider=provider).first()
        self.assertIsNotNone(booking)
        old_schedule = list(Appointment.objects.order_by('pk').values_list('pk', 'starts_at', 'patient_id', 'provider_id'))
        old_event_count = AppointmentEvent.objects.count()
        original_password = provider.password
        User.objects.filter(pk=provider.pk).update(
            email='demo-provider-morgan@example.com', first_name='Morgan', last_name='Patel',
        )
        Patient.objects.filter(pk=patient.pk).update(email='demo-patient-sam@example.com', name='Sam River')
        edited_patient = Patient.objects.get(email='demo-patient-priya.sharma@example.com')
        Patient.objects.filter(pk=edited_patient.pk).update(
            email='demo-patient-casey@example.com', name='Custom demo name',
        )

        self.seed()

        provider.refresh_from_db()
        patient.refresh_from_db()
        edited_patient.refresh_from_db()
        self.assertEqual((provider.get_full_name(), provider.email, provider.password),
                         ('Neha Patel', SCHEDULE_DEMO_PROVIDER, original_password))
        self.assertEqual((patient.name, patient.email), ('Meera Singh', 'demo-patient-meera.singh@example.com'))
        self.assertEqual((edited_patient.name, edited_patient.email),
                         ('Custom demo name', 'demo-patient-priya.sharma@example.com'))
        self.assertEqual(list(Appointment.objects.order_by('pk').values_list('pk', 'starts_at', 'patient_id', 'provider_id')),
                         old_schedule)
        self.assertEqual(AppointmentEvent.objects.count(), old_event_count)
        self.assertEqual(User.objects.count(), 4)
        self.assertEqual(Patient.objects.count(), 3)

    def test_existing_and_localized_demo_addresses_are_not_merged(self):
        old_email = 'demo-provider-morgan@example.com'
        for email in (old_email, SCHEDULE_DEMO_PROVIDER):
            User.objects.create_user(email, role=User.Role.PROVIDER)

        with self.assertRaisesMessage(CommandError, 'Multiple records match the reserved demo addresses'):
            self.seed()

        self.assertCountEqual(User.objects.values_list('email', flat=True), (old_email, SCHEDULE_DEMO_PROVIDER))
        self.assertFalse(Patient.objects.exists())
