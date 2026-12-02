import csv
from datetime import UTC, datetime, timedelta
from io import StringIO
from unittest.mock import patch

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import Appointment, Patient
from .services import create_bulk_availability


class BulkScheduleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.provider = User.objects.create_user('provider@example.com', role=User.Role.PROVIDER)
        cls.other = User.objects.create_user('other@example.com', role=User.Role.PROVIDER)
        cls.patient = Patient.objects.create(name='Demo Patient', phone='202-555-0101', email='patient@example.com')

    def setUp(self):
        self.client.force_login(self.desk)
        self.bulk_url = reverse('scheduling:bulk_availability')
        self.csv_url = reverse('scheduling:daily_schedule_csv')

    def bulk_data(self, **overrides):
        return {
            'provider': self.provider.pk, 'start_date': '2030-06-10', 'end_date': '2030-06-10',
            'weekdays': ['0'], 'blocks': '09:00-10:00', 'duration_minutes': 30,
        } | overrides

    def slot(self, starts_at, **fields):
        defaults = {'provider': self.provider, 'starts_at': starts_at, 'duration_minutes': 30}
        return Appointment.objects.create(**(defaults | fields))

    def csv_rows(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        return list(csv.reader(StringIO(response.content.decode('utf-8'))))

    def test_generates_complete_slots_for_selected_weekdays_and_inclusive_bounds(self):
        response = self.client.post(self.bulk_url, self.bulk_data(
            end_date='2030-06-17', weekdays=['0', '2'], blocks='09:00-10:20\n13:00-13:30',
        ))
        self.assertContains(response, 'Availability results')
        self.assertEqual(response.context['candidate_count'], 9)
        self.assertEqual(len(response.context['created']), 9)
        self.assertEqual(response.context['skipped'], [])
        expected = [
            datetime(2030, 6, day, hour, minute, tzinfo=UTC)
            for day in (10, 12, 17) for hour, minute in ((9, 0), (9, 30), (13, 0))
        ]
        self.assertEqual(list(Appointment.objects.order_by('starts_at').values_list('starts_at', flat=True)), expected)
        self.assertEqual(Appointment.objects.filter(
            provider=self.provider, patient__isnull=True, status=Appointment.Status.AVAILABLE, duration_minutes=30,
        ).count(), 9)

    def test_rejects_invalid_dates_weekdays_blocks_duration_and_provider(self):
        for data, field in (
            ({'start_date': 'bad'}, 'start_date'), ({'end_date': '2030-06-09'}, '__all__'),
            ({'weekdays': []}, 'weekdays'), ({'weekdays': ['7']}, 'weekdays'),
            ({'blocks': '09:00-25:00'}, 'blocks'), ({'blocks': '09:00-09:00'}, 'blocks'),
            ({'blocks': '23:00-01:00'}, 'blocks'), ({'blocks': '9 AM to 10 AM'}, 'blocks'),
            ({'blocks': '09:00-11:00\n10:00-12:00'}, 'blocks'),
            ({'duration_minutes': 0}, 'duration_minutes'), ({'duration_minutes': '2.5'}, 'duration_minutes'),
            ({'provider': self.desk.pk}, 'provider'), ({'provider': 'invalid'}, 'provider'),
        ):
            with self.subTest(data=data):
                response = self.client.post(self.bulk_url, self.bulk_data(**data))
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context['form'].errors)
        self.assertFalse(Appointment.objects.exists())

    def test_limits_date_range_and_slot_count_and_reports_when_no_slot_fits(self):
        response = self.client.post(self.bulk_url, self.bulk_data(end_date='2030-10-10'))
        self.assertContains(response, '93 days or fewer')
        response = self.client.post(self.bulk_url, self.bulk_data(blocks='08:00-17:00', duration_minutes=1))
        self.assertContains(response, 'at most 500 complete slots')
        response = self.client.post(self.bulk_url, self.bulk_data(duration_minutes=61))
        self.assertContains(response, 'No complete slots fit')
        response = self.client.post(self.bulk_url, self.bulk_data(weekdays=['1']))
        self.assertContains(response, 'No complete slots fit')
        self.assertFalse(Appointment.objects.exists())

    def test_bulk_uses_clinic_timezone_and_rejects_invalid_or_ambiguous_wall_times(self):
        with timezone.override('Asia/Kolkata'):
            response = self.client.post(self.bulk_url, self.bulk_data())
            self.assertEqual(response.context['created'][0].starts_at, datetime(2030, 6, 10, 3, 30, tzinfo=UTC))
        count = Appointment.objects.count()
        with timezone.override('America/New_York'):
            for day, blocks in (('2026-03-08', '02:00-03:30'), ('2026-11-01', '01:00-03:00')):
                with self.subTest(day=day):
                    response = self.client.post(self.bulk_url, self.bulk_data(
                        start_date=day, end_date=day, weekdays=['6'], blocks=blocks,
                    ))
                    self.assertIn('__all__', response.context['form'].errors)
                    self.assertContains(response, 'America/New_York')
            response = self.client.post(self.bulk_url, self.bulk_data(
                start_date='2026-03-08', end_date='2026-03-08', weekdays=['6'],
                blocks='01:00-04:00', duration_minutes=180,
            ))
            self.assertContains(response, 'crosses a clock change')
        self.assertEqual(Appointment.objects.count(), count)

    def test_collisions_skip_active_slots_and_archived_bookings_without_stopping_the_batch(self):
        start = datetime(2030, 6, 10, 9, tzinfo=UTC)
        active = self.slot(start)
        archived_booked = self.slot(start + timedelta(minutes=30), is_archived=True,
                                    patient=self.patient, status=Appointment.Status.CONFIRMED)
        archived_unbooked = self.slot(start + timedelta(hours=1), is_archived=True)
        self.slot(start + timedelta(minutes=90), provider=self.other)
        response = self.client.post(self.bulk_url, self.bulk_data(blocks='09:00-11:00'))
        self.assertEqual(response.context['candidate_count'], 4)
        self.assertEqual(len(response.context['created']), 2)
        self.assertEqual([starts_at for starts_at, _ in response.context['skipped']], [active.starts_at, archived_booked.starts_at])
        self.assertContains(response, 'This time overlaps another slot or active booking', count=2)
        self.assertContains(response, '2030-06-10 09:30 UTC')
        archived_booked.refresh_from_db()
        archived_unbooked.refresh_from_db()
        self.assertTrue(archived_unbooked.is_archived)
        self.assertEqual((archived_booked.is_archived, archived_booked.status, archived_booked.patient), (
            True, Appointment.Status.CONFIRMED, self.patient,
        ))

    def test_rerunning_a_batch_does_not_duplicate_slots(self):
        first = self.client.post(self.bulk_url, self.bulk_data())
        second = self.client.post(self.bulk_url, self.bulk_data())
        self.assertEqual(len(first.context['created']), 2)
        self.assertEqual(len(second.context['created']), 0)
        self.assertEqual(len(second.context['skipped']), 2)
        self.assertEqual(Appointment.objects.count(), 2)

    def test_unexpected_write_failure_rolls_back_the_entire_batch(self):
        create = Appointment.objects.create

        def fail_on_second(**fields):
            if Appointment.objects.exists():
                raise IntegrityError('unexpected write failure')
            return create(**fields)

        with patch.object(Appointment.objects, 'create', side_effect=fail_on_second):
            with self.assertRaisesMessage(IntegrityError, 'unexpected write failure'):
                self.client.post(self.bulk_url, self.bulk_data())
        self.assertFalse(Appointment.objects.exists())

    def test_bulk_requires_front_desk_and_csrf(self):
        self.client.force_login(self.provider)
        self.assertEqual(self.client.get(self.bulk_url).status_code, 403)
        self.assertEqual(self.client.post(self.bulk_url, self.bulk_data()).status_code, 403)
        with self.assertRaises(PermissionDenied):
            create_bulk_availability(actor=self.provider, provider_id=self.provider.pk, starts=[], duration_minutes=30)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.desk)
        self.assertContains(client.get(self.bulk_url), 'csrfmiddlewaretoken')
        self.assertEqual(client.post(self.bulk_url, self.bulk_data()).status_code, 403)
        self.assertFalse(Appointment.objects.exists())

    def test_csv_uses_local_date_and_provider_filter_and_excludes_archived_rows(self):
        first = datetime(2030, 6, 9, 18, 30, tzinfo=UTC)
        available = self.slot(first)
        booked = self.slot(first + timedelta(hours=2), provider=self.other, patient=self.patient, status=Appointment.Status.CONFIRMED)
        completed = self.slot(first + timedelta(hours=5), patient=self.patient, status=Appointment.Status.COMPLETED)
        self.slot(first + timedelta(hours=1), is_archived=True, patient=self.patient, status=Appointment.Status.REQUESTED)
        self.slot(first + timedelta(hours=1), is_archived=True)
        self.slot(first - timedelta(seconds=1))
        self.slot(first + timedelta(days=1))
        with timezone.override('Asia/Kolkata'):
            response = self.client.get(self.csv_url, {'date': '2030-06-10'})
            filtered = self.csv_rows(self.client.get(self.csv_url, {'date': '2030-06-10', 'provider': self.provider.pk}))
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="schedule-2030-06-10.csv"')
        self.assertIn('no-store', response['Cache-Control'])
        rows = self.csv_rows(response)
        self.assertEqual(rows[0], ['Appointment ID', 'Schedule date', 'Start time', 'Duration (minutes)', 'Scheduling provider', 'Patient name', 'Status'])
        self.assertEqual(rows[1:], [
            [str(available.pk), '2030-06-10', '00:00:00', '30', self.provider.email, '', 'Available'],
            [str(booked.pk), '2030-06-10', '02:00:00', '30', self.other.email, self.patient.name, 'Confirmed'],
            [str(completed.pk), '2030-06-10', '05:00:00', '30', self.provider.email, self.patient.name, 'Completed'],
        ])
        self.assertEqual(filtered, [rows[0], rows[1], rows[3]])
        self.assertNotContains(response, self.patient.phone)
        self.assertNotContains(response, self.patient.email)

    def test_csv_preserves_unicode_commas_and_quotes_and_neutralizes_formula_like_names(self):
        self.provider.first_name = 'Zoë, "Demo"'
        self.provider.save(update_fields=['first_name'])
        self.patient.name = '  =1+1'
        self.patient.save(update_fields=['name'])
        self.slot(datetime(2030, 6, 10, 9, tzinfo=UTC), patient=self.patient, status=Appointment.Status.REQUESTED)
        other_patient = Patient.objects.create(name='Müller, "Demo"', phone='202-555-0102')
        self.other.first_name = '＠Demo'
        self.other.save(update_fields=['first_name'])
        self.slot(datetime(2030, 6, 10, 10, tzinfo=UTC), provider=self.other, patient=other_patient,
                  status=Appointment.Status.REQUESTED)
        rows = self.csv_rows(self.client.get(self.csv_url, {'date': '2030-06-10'}))
        self.assertEqual(rows[1][4:6], ['Zoë, "Demo"', "'  =1+1"])
        self.assertEqual(rows[2][4:6], ["'＠Demo", 'Müller, "Demo"'])

    def test_csv_only_accepts_authorized_get_with_valid_parameters(self):
        self.assertContains(self.client.get(self.csv_url), 'Download CSV')
        for data, field in (({'date': 'bad'}, 'date'), ({'date': '9999-12-31'}, 'date'),
                            ({'date': '2030-06-10', 'provider': self.desk.pk}, 'provider')):
            response = self.client.get(self.csv_url, data)
            self.assertIn(field, response.context['form'].errors)
            self.assertNotIn('Content-Disposition', response)
        self.assertEqual(self.client.post(self.csv_url, {'date': '2030-06-10'}).status_code, 405)
        self.client.force_login(self.provider)
        self.assertEqual(self.client.get(self.csv_url, {'date': '2030-06-10'}).status_code, 403)
        anonymous = Client().get(self.csv_url, {'date': '2030-06-10'})
        self.assertEqual(anonymous.status_code, 302)
        self.assertNotIn('Content-Disposition', anonymous)
