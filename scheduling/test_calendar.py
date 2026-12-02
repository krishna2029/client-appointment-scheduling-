from datetime import UTC, datetime, timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import Appointment, Patient, SupportingProvider


Status = Appointment.Status


class ScheduleCalendarTests(TestCase):
    starts_at = datetime(2030, 6, 12, 10, tzinfo=UTC)

    @classmethod
    def setUpTestData(cls):
        cls.desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.provider = User.objects.create_user('provider@example.com', role=User.Role.PROVIDER)
        cls.other = User.objects.create_user('other@example.com', role=User.Role.PROVIDER)
        cls.outside = User.objects.create_user('outside@example.com', role=User.Role.PROVIDER)
        cls.patient = Patient.objects.create(name='Demo Patient', phone='202-555-0101', email='patient@example.com')

    def setUp(self):
        self.page = reverse('scheduling:schedule_calendar')
        self.feed = reverse('scheduling:schedule_calendar_events')
        self.client.force_login(self.desk)

    def appointment(self, status=Status.AVAILABLE, **fields):
        defaults = {
            'provider': self.provider, 'patient': None if status == Status.AVAILABLE else self.patient,
            'starts_at': self.starts_at, 'duration_minutes': 30, 'status': status,
        }
        return Appointment.objects.create(**(defaults | fields))

    def events(self, **query):
        return self.client.get(self.feed, {'start': '2030-06-12T00:00:00Z', 'end': '2030-06-13T00:00:00Z'} | query)

    def assert_events(self, response, appointments):
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([event['id'] for event in response.json()], [appointment.pk for appointment in appointments])

    def test_front_desk_sees_available_and_booked_rows_and_excludes_archives(self):
        own = self.appointment()
        booked = self.appointment(Status.CONFIRMED, provider=self.other)
        completed = self.appointment(Status.COMPLETED, provider=self.outside)
        self.appointment(is_archived=True)
        self.appointment(Status.REQUESTED, is_archived=True)
        self.assert_events(self.events(), [own, booked, completed])

    def test_provider_sees_own_availability_and_scheduled_or_supported_bookings(self):
        own = self.appointment()
        scheduled = self.appointment(Status.REQUESTED)
        supported = self.appointment(Status.CONFIRMED, provider=self.other)
        SupportingProvider.objects.create(appointment=supported, provider=self.provider)
        SupportingProvider.objects.create(appointment=supported, provider=self.outside)
        self.appointment(provider=self.other)
        self.appointment(Status.CONFIRMED, provider=self.outside)
        self.client.force_login(self.provider)
        self.assert_events(self.events(), [own, scheduled, supported])
        self.assertContains(self.client.get(self.page), self.other.email)
        self.assertNotContains(self.client.get(self.page), self.outside.email)
        self.assertEqual(self.client.post(reverse('scheduling:appointment_status', args=[supported.pk]), {
            'status': Status.CHECKED_IN,
        }).status_code, 404)

    def test_provider_filter_is_for_the_scheduling_provider_and_respects_scope(self):
        self.appointment()
        supported = self.appointment(Status.CONFIRMED, provider=self.other)
        SupportingProvider.objects.create(appointment=supported, provider=self.provider)
        outside = self.appointment(Status.CONFIRMED, provider=self.outside)
        self.assert_events(self.events(provider=self.outside.pk), [outside])
        self.client.force_login(self.provider)
        self.assert_events(self.events(provider=self.other.pk), [supported])
        self.assertEqual(self.events(provider=self.outside.pk).status_code, 400)
        self.assertEqual(self.events(provider='invalid').status_code, 400)

    def test_date_range_includes_intersecting_events_and_excludes_touching_boundaries(self):
        range_start = self.starts_at.replace(hour=0)
        range_end = range_start + timedelta(days=1)
        self.appointment(starts_at=range_start - timedelta(minutes=30))
        overlaps_start = self.appointment(starts_at=range_start - timedelta(minutes=15))
        at_start = self.appointment(starts_at=range_start)
        overlaps_end = self.appointment(starts_at=range_end - timedelta(minutes=15))
        self.appointment(starts_at=range_end)
        self.assert_events(self.events(), [overlaps_start, at_start, overlaps_end])

    def test_invalid_missing_reversed_and_oversized_ranges_are_rejected(self):
        self.assertEqual(self.client.get(self.feed).status_code, 400)
        for dates in ({'start': 'invalid'}, {'end': '2030-06-11T00:00:00Z'}, {'end': '2030-07-28T00:00:00Z'}):
            with self.subTest(dates=dates):
                response = self.events(**dates)
                self.assertEqual(response.status_code, 400)
                self.assertIn('errors', response.json())
        self.assert_events(self.events(end='2030-07-27T00:00:00Z'), [])

    def test_serialization_is_minimal_localized_and_links_to_authorized_details(self):
        slot = self.appointment()
        booking = self.appointment(Status.CONFIRMED)
        with timezone.override('Asia/Kolkata'):
            response = self.events(start='2030-06-12T15:00:00+05:30', end='2030-06-12T16:00:00+05:30')
            self.assertContains(self.client.get(self.page), 'data-timezone="Asia/Kolkata"')
        self.assert_events(response, [slot, booking])
        available, booked = response.json()
        self.assertEqual(set(booked), {'id', 'title', 'start', 'end', 'url', 'color'})
        self.assertEqual(booked['start'], '2030-06-12T15:30:00+05:30')
        self.assertEqual(booked['end'], '2030-06-12T16:00:00+05:30')
        self.assertEqual(booked['title'], 'Confirmed · Demo Patient')
        self.assertNotEqual(booked['color'], available['color'])
        self.assertEqual(booked['url'], reverse('scheduling:appointment_detail', args=[booking.pk]))
        self.assertEqual(available['url'], reverse('scheduling:availability_detail', args=[slot.pk]))
        self.assertTrue(all(self.client.get(event['url']).status_code == 200 for event in (available, booked)))
        self.assertNotContains(response, self.patient.email)
        self.assertNotContains(response, self.patient.phone)
        self.assertIn('no-store', response['Cache-Control'])

    def test_calendar_is_read_only_and_requires_a_clinic_role(self):
        self.assertEqual(self.client.post(self.feed).status_code, 405)
        admin = User.objects.create_superuser('admin@example.com')
        self.client.force_login(admin)
        self.assertEqual(self.client.get(self.page).status_code, 403)
        self.assertEqual(self.events().status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.page).status_code, 302)
        self.assertEqual(self.events().status_code, 302)
