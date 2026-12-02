from datetime import timedelta

from django.contrib import admin
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import Appointment, AppointmentEvent, Patient
from .services import (
    add_supporting_provider, book_appointment, change_appointment_status, reassign_appointment,
    remove_supporting_provider, save_visit_note, set_booking_archived,
)


class AuditTimelineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.provider = User.objects.create_user('scheduler@example.com', role=User.Role.PROVIDER)
        cls.support = User.objects.create_user('support@example.com', role=User.Role.PROVIDER)
        cls.other = User.objects.create_user('other@example.com', role=User.Role.PROVIDER)
        cls.patient = Patient.objects.create(name='Demo Patient', phone='202-555-0101')
        cls.slot = Appointment.objects.create(provider=cls.provider, starts_at=timezone.now(), duration_minutes=30)

    def setUp(self):
        self.client.force_login(self.desk)
        self.url = reverse('scheduling:appointment_detail', args=[self.slot.pk])

    def book(self):
        book_appointment(actor=self.desk, appointment_id=self.slot.pk, patient_id=self.patient.pk)

    def test_full_timeline_renders_existing_event_types_and_historical_values(self):
        self.book()
        change_appointment_status(actor=self.desk, appointment_id=self.slot.pk, target=Appointment.Status.CONFIRMED)
        add_supporting_provider(actor=self.desk, appointment_id=self.slot.pk, provider_id=self.support.pk)
        note = save_visit_note(actor=self.support, appointment_id=self.slot.pk, content='Original note observation.')
        save_visit_note(actor=self.support, appointment_id=self.slot.pk, note_id=note.pk, content='Revised observation.')
        remove_supporting_provider(actor=self.desk, appointment_id=self.slot.pk, provider_id=self.support.pk)
        reassign_appointment(actor=self.desk, appointment_id=self.slot.pk, provider_id=self.other.pk)
        change_appointment_status(actor=self.desk, appointment_id=self.slot.pk, target=Appointment.Status.CANCELLED,
                                  cancellation_reason='Patient requested a different date.')
        set_booking_archived(actor=self.desk, appointment_id=self.slot.pk, archived=True)

        response = self.client.get(self.url)
        self.assertEqual(len(response.context['timeline']), 9)
        for text in (
            'Audit timeline', 'Available → Requested', 'Requested → Confirmed', 'Confirmed → Cancelled',
            'Patient requested a different date.', 'Provider reassigned', 'scheduler@example.com → other@example.com',
            'Supporting provider added', 'Supporting provider removed', 'Visit note added', 'Visit note updated',
            f'Note #{note.pk} by {self.support.email}', 'Appointment archived.', self.desk.email, 'datetime=',
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)
        self.assertNotContains(response, 'Original note observation.')

    def test_timeline_orders_by_timestamp_then_primary_key_and_only_includes_this_appointment(self):
        self.book()
        first = self.slot.events.get()
        change_appointment_status(actor=self.desk, appointment_id=self.slot.pk, target=Appointment.Status.CONFIRMED)
        second = self.slot.events.exclude(pk=first.pk).get()
        change_appointment_status(actor=self.desk, appointment_id=self.slot.pk, target=Appointment.Status.CHECKED_IN)
        third = self.slot.events.exclude(pk__in=[first.pk, second.pk]).get()
        stamp = timezone.now()
        self.slot.events.filter(pk__in=[first.pk, second.pk]).update(created_at=stamp)
        self.slot.events.filter(pk=third.pk).update(created_at=stamp - timedelta(seconds=1))
        unrelated = Appointment.objects.create(provider=self.other, starts_at=timezone.now(), duration_minutes=30)
        book_appointment(actor=self.desk, appointment_id=unrelated.pk, patient_id=self.patient.pk)
        response = self.client.get(self.url)
        self.assertEqual([event.pk for event, _ in response.context['timeline']], [third.pk, first.pk, second.pk])

    def test_archived_history_uses_scheduling_and_supporting_visibility(self):
        self.book()
        add_supporting_provider(actor=self.desk, appointment_id=self.slot.pk, provider_id=self.support.pk)
        set_booking_archived(actor=self.desk, appointment_id=self.slot.pk, archived=True)
        for user in (self.desk, self.provider, self.support):
            with self.subTest(role=user):
                self.client.force_login(user)
                self.assertContains(self.client.get(self.url), 'Audit timeline')
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.client.logout()
        response = self.client.get(self.url)
        self.assertRedirects(response, f'{reverse("accounts:login")}?next={self.url}')

    def test_no_application_or_admin_event_mutation_routes(self):
        self.book()
        event = self.slot.events.get()
        self.assertFalse(admin.site.is_registered(AppointmentEvent))
        for action in ('edit', 'delete'):
            url = f'{self.url}events/{event.pk}/{action}/'
            self.assertEqual(self.client.post(url, {'old_value': 'replacement'}).status_code, 404)
        superuser = User.objects.create_superuser('admin@example.com')
        self.client.force_login(superuser)
        for action in ('change', 'delete'):
            url = f'/admin/scheduling/appointmentevent/{event.pk}/{action}/'
            self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 404)
        event.refresh_from_db()
        self.assertEqual((event.old_value['status'], event.new_value['status']), ('AVAILABLE', 'REQUESTED'))

    def test_timeline_keeps_provider_identifier_when_previous_provider_is_gone(self):
        self.book()
        reassign_appointment(actor=self.desk, appointment_id=self.slot.pk, provider_id=self.other.pk)
        provider_id = self.provider.pk
        self.provider.delete()
        self.assertContains(self.client.get(self.url), f'Provider #{provider_id} → other@example.com')
