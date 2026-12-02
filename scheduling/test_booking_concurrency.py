import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from django.core.exceptions import ValidationError
from django.db import connections
from django.test import SimpleTestCase, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from accounts.models import User

from .models import Appointment, Patient
from .services import AvailabilityConflict, book_appointment, save_availability


class BookingConcurrencyTests(SimpleTestCase):
    def test_two_bookings_for_one_slot_using_file_backed_sqlite(self):
        # A separate process gives the workers real connections to an isolated file database.
        with TemporaryDirectory(prefix='clinic-booking-') as directory:
            result = subprocess.run(
                [sys.executable, '-B', '-c',
                 'import django, sys\nfrom django.conf import settings\n'
                 'settings.DATABASES["default"]["NAME"] = sys.argv[1]\n'
                 'django.setup()\nfrom scheduling.test_booking_concurrency import run_booking_race\n'
                 'run_booking_race()',
                 str(Path(directory) / 'race.sqlite3')],
                env={**os.environ, 'DJANGO_SETTINGS_MODULE': 'config.settings', 'DATABASE_URL': '', 'RENDER': ''},
                cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=45,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def run_booking_race():
    from django.core.management import call_command

    call_command('migrate', verbosity=0, interactive=False)
    desk = User.objects.create_user('desk-race@example.com', role=User.Role.FRONT_DESK)
    provider = User.objects.create_user('provider-race@example.com', role=User.Role.PROVIDER)
    patients = [Patient.objects.create(name=f'Demo Patient {i}', phone='202-555-0101') for i in range(2)]
    slot = Appointment.objects.create(provider=provider, starts_at=timezone.now(), duration_minutes=30)
    ready = Barrier(2, timeout=10)

    def attempt(patient_id):
        try:
            ready.wait()
            book_appointment(actor=desk, appointment_id=slot.pk, patient_id=patient_id)
        except ValidationError as error:
            assert error.messages == ['This slot is already booked.'], error.messages
            return None
        finally:
            connections.close_all()
        return patient_id

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(attempt, [patient.pk for patient in patients]))
    winners = [patient_id for patient_id in results if patient_id is not None]
    slot.refresh_from_db()
    assert winners == [slot.patient_id], results
    assert Appointment.objects.count() == 1
    assert slot.status == Appointment.Status.REQUESTED
    assert slot.events.get().new_value['patient_id'] == slot.patient_id
    connections.close_all()


@skipUnlessDBFeature('has_select_for_update')
class PostgreSQLSchedulingConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.desk = User.objects.create_user('desk-race@example.com', role=User.Role.FRONT_DESK)
        self.provider = User.objects.create_user('provider-race@example.com', role=User.Role.PROVIDER)
        self.starts_at = timezone.now() + timedelta(days=1)

    def race(self, operation, inputs, expected_exception):
        ready = Barrier(2, timeout=10)

        def attempt(value):
            try:
                ready.wait()
                return operation(value).pk
            except expected_exception as error:
                return error.messages[0]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            return list(executor.map(attempt, inputs))

    def test_two_bookings_for_one_slot(self):
        slot = save_availability(
            actor=self.desk, provider_id=self.provider.pk, starts_at=self.starts_at, duration_minutes=30,
        )
        patients = [Patient.objects.create(name=f'Demo Patient {index}') for index in range(2)]

        def book(patient):
            return book_appointment(actor=self.desk, appointment_id=slot.pk, patient_id=patient.pk)

        self.assertCountEqual(self.race(book, patients, ValidationError), [slot.pk, 'This slot is already booked.'])
        slot.refresh_from_db()
        self.assertIn(slot.patient_id, [patient.pk for patient in patients])
        self.assertEqual(slot.status, Appointment.Status.REQUESTED)
        self.assertEqual(slot.events.get().new_value['patient_id'], slot.patient_id)

    def test_two_overlapping_slots_for_one_provider(self):
        def create(starts_at):
            return save_availability(
                actor=self.desk, provider_id=self.provider.pk, starts_at=starts_at, duration_minutes=30,
            )

        outcomes = self.race(create, [self.starts_at, self.starts_at + timedelta(minutes=15)], AvailabilityConflict)
        self.assertCountEqual(outcomes, [
            Appointment.objects.get().pk,
            'This time overlaps another slot or active booking for this provider.',
        ])
