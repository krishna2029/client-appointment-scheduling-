from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import AlertDismissal, Appointment, Patient
from .services import appointment_alerts_for, change_appointment_status


class AppointmentAlertTests(TestCase):
    now = datetime(2030, 6, 10, 10, tzinfo=UTC)

    @classmethod
    def setUpTestData(cls):
        cls.desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.other_desk = User.objects.create_user('other-desk@example.com', role=User.Role.FRONT_DESK)
        cls.provider = User.objects.create_user('provider@example.com', role=User.Role.PROVIDER)
        cls.patient = Patient.objects.create(name='Demo Patient', phone='202-555-0101')

    def setUp(self):
        self.client.force_login(self.desk)
        self.list_url = reverse('scheduling:appointment_alert_list')

    def appointment(self, offset, **fields):
        defaults = {
            'provider': self.provider, 'patient': self.patient, 'status': Appointment.Status.REQUESTED,
            'starts_at': self.now + offset, 'duration_minutes': 30,
        }
        return Appointment.objects.create(**(defaults | fields))

    def dismiss_url(self, appointment):
        return reverse('scheduling:appointment_alert_dismiss', args=[appointment.pk])

    def visible(self, at, user=None):
        return list(appointment_alerts_for(user or self.desk, now=at).order_by('starts_at', 'pk'))

    @contextmanager
    def alert_clock(self, now):
        options = {'now.return_value': now}
        with (
            patch('scheduling.services.timezone', wraps=timezone, **options),
            patch('scheduling.alert_views.timezone', wraps=timezone, **options),
        ):
            yield

    def test_24_hour_limit_includes_exact_boundary_and_excludes_current_or_past_starts(self):
        limit = self.appointment(timedelta(hours=24))
        just_inside = self.appointment(timedelta(microseconds=1))
        self.appointment(timedelta(hours=24, microseconds=1))
        self.appointment(timedelta())
        self.appointment(timedelta(seconds=-1))
        self.assertEqual(self.visible(self.now), [just_inside, limit])

    def test_early_dismissal_reappears_at_exactly_one_hour_and_final_hour_dismissal_persists(self):
        appointment = self.appointment(timedelta(hours=2))
        url = self.dismiss_url(appointment)
        with self.alert_clock(self.now):
            self.assertRedirects(self.client.post(url), self.list_url)
        dismissal = AlertDismissal.objects.get()
        self.assertEqual(dismissal.dismissed_at, self.now)
        threshold = self.now + timedelta(hours=1)
        self.assertEqual(self.visible(threshold - timedelta(microseconds=1)), [])
        self.assertEqual(self.visible(threshold), [appointment])
        with self.alert_clock(threshold):
            self.assertRedirects(self.client.post(url), self.list_url)
        dismissal.refresh_from_db()
        self.assertEqual(dismissal.dismissed_at, threshold)
        self.assertEqual(AlertDismissal.objects.count(), 1)
        self.assertEqual(self.visible(threshold), [])
        self.assertEqual(self.visible(appointment.starts_at - timedelta(microseconds=1)), [])

    def test_final_hour_first_dismissal_is_scoped_to_the_front_desk_user(self):
        appointment = self.appointment(timedelta(minutes=30))
        with self.alert_clock(self.now):
            self.assertRedirects(self.client.post(self.dismiss_url(appointment)), self.list_url)
        self.assertEqual(self.visible(self.now, self.desk), [])
        self.assertEqual(self.visible(self.now, self.other_desk), [appointment])
        with self.assertRaises(IntegrityError), transaction.atomic():
            AlertDismissal.objects.create(appointment=appointment, user=self.desk, dismissed_at=self.now)

    def test_alert_list_and_shared_navigation_badges_agree_and_link_to_details(self):
        earlier = self.appointment(timedelta(hours=3))
        archived = self.appointment(timedelta(hours=4), is_archived=True)
        unrelated = self.appointment(timedelta(hours=25))
        with self.alert_clock(self.now):
            response = self.client.get(self.list_url)
            self.assertEqual(response.context['alerts'], [earlier, archived])
            self.assertContains(response, '<span class="badge text-bg-warning">2</span>', html=True)
            self.assertContains(response, reverse('scheduling:appointment_detail', args=[archived.pk]))
            self.assertNotContains(response, reverse('scheduling:appointment_detail', args=[unrelated.pk]))
            self.assertContains(response, 'Archived')
            dashboard = self.client.get(reverse('dashboard:front_desk'))
            self.assertContains(dashboard, '<span class="badge text-bg-warning">2</span>', html=True)
            self.assertRedirects(self.client.post(self.dismiss_url(earlier)), self.list_url)
            dashboard = self.client.get(reverse('dashboard:front_desk'))
            self.assertContains(dashboard, '<span class="badge text-bg-warning">1</span>', html=True)
            self.assertEqual(self.client.get(self.list_url).context['alert_count'], 1)

    def test_alert_labels_distinguish_the_exact_final_hour(self):
        self.appointment(timedelta(hours=1))
        self.appointment(timedelta(hours=1, seconds=1))
        with self.alert_clock(self.now):
            response = self.client.get(self.list_url)
        self.assertContains(response, '<p class="alert-priority mb-1">Final hour</p>', count=1, html=True)
        self.assertContains(response, '<p class="alert-priority mb-1">Within 24 hours</p>', count=1, html=True)

    def test_confirmation_and_cancellation_remove_alerts_and_leave_zero_badge(self):
        confirmed = self.appointment(timedelta(hours=2))
        cancelled = self.appointment(timedelta(hours=4))
        self.appointment(timedelta(hours=6), patient=None, status=Appointment.Status.AVAILABLE)
        self.assertEqual(self.visible(self.now), [confirmed, cancelled])
        change_appointment_status(actor=self.desk, appointment_id=confirmed.pk, target=Appointment.Status.CONFIRMED)
        change_appointment_status(actor=self.desk, appointment_id=cancelled.pk, target=Appointment.Status.CANCELLED,
                                  cancellation_reason='Demo cancellation.')
        with self.alert_clock(self.now):
            response = self.client.get(self.list_url)
            self.assertEqual(response.context['alerts'], [])
            self.assertContains(response, 'No unconfirmed appointment alerts.')
            self.assertContains(response, '<span class="badge text-bg-warning">0</span>', html=True)
            for appointment in (confirmed, cancelled):
                self.assertEqual(self.client.post(self.dismiss_url(appointment)).status_code, 404)
        self.assertFalse(AlertDismissal.objects.exists())

    def test_only_front_desk_can_view_alerts_dismiss_or_see_navigation_badge(self):
        appointment = self.appointment(timedelta(hours=1))
        self.client.force_login(self.provider)
        self.assertNotContains(self.client.get(reverse('dashboard:provider')), self.list_url)
        self.assertEqual(self.client.get(self.list_url).status_code, 403)
        self.assertEqual(self.client.post(self.dismiss_url(appointment)).status_code, 403)
        anonymous = Client()
        self.assertEqual(anonymous.get(self.list_url).status_code, 302)
        self.assertEqual(anonymous.post(self.dismiss_url(appointment)).status_code, 302)
        self.assertFalse(AlertDismissal.objects.exists())

    def test_dismissal_requires_a_csrf_protected_post(self):
        appointment = self.appointment(timedelta(minutes=30))
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.desk)
        url = self.dismiss_url(appointment)
        with self.alert_clock(self.now):
            self.assertEqual(client.get(url).status_code, 405)
            self.assertEqual(client.post(url).status_code, 403)
            self.assertContains(client.get(self.list_url), 'csrfmiddlewaretoken')
            response = client.post(url, {'csrfmiddlewaretoken': client.cookies['csrftoken'].value})
            self.assertRedirects(response, self.list_url)
        self.assertEqual(AlertDismissal.objects.count(), 1)

    def test_future_dismissal_timestamp_is_ignored_and_out_of_window_posts_are_rejected(self):
        appointment = self.appointment(timedelta(minutes=30))
        AlertDismissal.objects.create(appointment=appointment, user=self.desk, dismissed_at=self.now + timedelta(minutes=1))
        too_far = self.appointment(timedelta(hours=25))
        self.assertEqual(self.visible(self.now), [appointment])
        with self.alert_clock(self.now):
            self.assertEqual(self.client.post(self.dismiss_url(too_far)).status_code, 404)
        self.assertEqual(AlertDismissal.objects.count(), 1)
