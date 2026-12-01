import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from django.test import SimpleTestCase


class BookingConcurrencyTests(SimpleTestCase):
    def test_two_bookings_for_one_slot_using_file_backed_sqlite(self):
        # A separate process gives the workers real connections to an isolated file database.
        with TemporaryDirectory(prefix='clinic-booking-') as directory:
            result = subprocess.run(
                [sys.executable, '-B', '-c',
                 'import sys; from scheduling.test_booking_concurrency import run_booking_race; run_booking_race(sys.argv[1])',
                 str(Path(directory) / 'race.sqlite3')],
                env={**os.environ, 'DJANGO_SETTINGS_MODULE': 'config.settings'},
                cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=45,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def run_booking_race(database_path):
    import django
    from django.conf import settings

    settings.DATABASES['default']['NAME'] = database_path
    django.setup()

    from django.core.exceptions import ValidationError
    from django.core.management import call_command
    from django.db import connections
    from django.utils import timezone

    from accounts.models import User

    from .models import Appointment, Patient
    from .services import book_appointment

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
