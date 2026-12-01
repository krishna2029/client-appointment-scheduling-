from datetime import timedelta
from unittest.mock import patch

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import Appointment, AppointmentEvent, Patient
from .services import book_appointment, change_appointment_status, reassign_appointment, set_booking_archived


Status = Appointment.Status


class AppointmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.provider = User.objects.create_user('provider@example.com', role=User.Role.PROVIDER)
        cls.other = User.objects.create_user('other@example.com', role=User.Role.PROVIDER)
        cls.patient = Patient.objects.create(name='Demo Patient', phone='202-555-0101')
        cls.start = timezone.now().replace(microsecond=0) + timedelta(days=1)

    def setUp(self):
        self.client.force_login(self.desk)

    def make_appointment(self, status=Status.REQUESTED, **fields):
        defaults = {
            'provider': self.provider, 'starts_at': self.start, 'duration_minutes': 30,
            'status': status, 'patient': None if status == Status.AVAILABLE else self.patient,
        }
        return Appointment.objects.create(**(defaults | fields))

    def post_action(self, action, appointment, data=None, *, follow=False):
        url = reverse(f'scheduling:appointment_{action}', args=[appointment.pk])
        return self.client.post(url, data or {}, follow=follow)

    def test_booking_uses_same_row_and_records_exact_status_change(self):
        slot = self.make_appointment(Status.AVAILABLE)
        response = self.post_action('book', slot, {'patient': self.patient.pk}, follow=True)
        self.assertContains(response, 'Patient booked.')
        self.assertEqual(Appointment.objects.count(), 1)
        slot.refresh_from_db()
        self.assertEqual((slot.status, slot.patient, slot.starts_at, slot.provider), (
            Status.REQUESTED, self.patient, self.start, self.provider,
        ))
        event = slot.events.get()
        self.assertEqual((event.actor, event.event_type), (self.desk, AppointmentEvent.Type.STATUS_CHANGED))
        self.assertEqual(event.old_value, {'status': Status.AVAILABLE, 'patient_id': None})
        self.assertEqual(event.new_value, {'status': Status.REQUESTED, 'patient_id': self.patient.pk})
        self.assertGreaterEqual(event.created_at, slot.updated_at)

    def test_book_form_links_to_patient_creation_and_returns_with_patient_selected(self):
        slot = self.make_appointment(Status.AVAILABLE)
        book_url = reverse('scheduling:appointment_book', args=[slot.pk])
        add_url = reverse('scheduling:booking_patient_create', args=[slot.pk])
        self.assertContains(self.client.get(book_url), add_url)
        response = self.client.post(add_url, {'name': 'New Demo Patient', 'phone': '202-555-0102'})
        patient = Patient.objects.get(name='New Demo Patient')
        self.assertRedirects(response, f'{book_url}?patient={patient.pk}')
        self.assertContains(self.client.get(response.url), f'<option value="{patient.pk}" selected>New Demo Patient (202-555-0102)</option>', html=True)
        slot.refresh_from_db()
        self.assertIsNone(slot.patient)

    def test_repeat_and_archived_booking_attempts_leave_rows_and_events_unchanged(self):
        slot = self.make_appointment(Status.AVAILABLE)
        archived = self.make_appointment(Status.AVAILABLE, is_archived=True)
        self.post_action('book', slot, {'patient': self.patient.pk})
        self.assertContains(self.post_action('book', slot, {'patient': self.patient.pk}), 'already booked')
        self.assertContains(self.post_action('book', archived, {'patient': self.patient.pk}), 'Restore this archived slot')
        archived.refresh_from_db()
        self.assertEqual(archived.status, Status.AVAILABLE)
        self.assertEqual(AppointmentEvent.objects.count(), 1)
        self.assertEqual(Appointment.objects.count(), 2)

    def test_booking_rechecks_capacity_and_requires_an_existing_patient(self):
        slot = self.make_appointment(Status.AVAILABLE)
        self.make_appointment(Status.CONFIRMED, is_archived=True)
        self.assertContains(self.post_action('book', slot, {'patient': self.patient.pk}), 'overlaps another slot')
        response = self.post_action('book', slot, {'patient': self.patient.pk + 999})
        self.assertIn('patient', response.context['form'].errors)
        slot.refresh_from_db()
        self.assertIsNone(slot.patient)
        self.assertFalse(slot.events.exists())

    def test_confirm_check_in_and_complete_record_ordered_events(self):
        appointment = self.make_appointment()
        self.post_action('status', appointment, {'status': Status.CONFIRMED})
        self.client.force_login(self.provider)
        response = self.client.get(reverse('scheduling:appointment_detail', args=[appointment.pk]))
        self.assertContains(response, 'Check in')
        self.assertNotContains(response, 'Cancel appointment')
        self.post_action('status', appointment, {'status': Status.CHECKED_IN})
        self.post_action('status', appointment, {'status': Status.COMPLETED})
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, Status.COMPLETED)
        self.assertEqual(list(appointment.events.order_by('pk').values_list('actor_id', 'old_value', 'new_value')), [
            (self.desk.pk, {'status': Status.REQUESTED}, {'status': Status.CONFIRMED}),
            (self.provider.pk, {'status': Status.CONFIRMED}, {'status': Status.CHECKED_IN}),
            (self.provider.pk, {'status': Status.CHECKED_IN}, {'status': Status.COMPLETED}),
        ])

    def test_skipped_and_terminal_transitions_are_rejected(self):
        appointment = self.make_appointment()
        response = self.post_action('status', appointment, {'status': Status.COMPLETED}, follow=True)
        self.assertContains(response, 'Cannot change an appointment from Requested to Completed.')
        self.assertContains(self.post_action('status', appointment, {'status': 'invalid'}, follow=True), 'Choose a valid appointment status.')
        slot = self.make_appointment(Status.AVAILABLE)
        response = self.post_action('status', slot, {'status': Status.REQUESTED}, follow=True)
        self.assertContains(response, 'Book this slot through the booking form before changing its status.')
        for status in (Status.COMPLETED, Status.CANCELLED, Status.NO_SHOW):
            with self.subTest(status=status):
                terminal = self.make_appointment(status)
                response = self.post_action('status', terminal, {'status': Status.CONFIRMED}, follow=True)
                self.assertContains(response, 'terminal status')
        self.assertFalse(AppointmentEvent.objects.exists())

    def test_cancellation_requires_reason_and_cannot_happen_after_check_in(self):
        for status in (Status.REQUESTED, Status.CONFIRMED):
            with self.subTest(status=status):
                appointment = self.make_appointment(status)
                response = self.post_action('status', appointment, {'status': Status.CANCELLED, 'cancellation_reason': '   '}, follow=True)
                self.assertContains(response, 'Enter a cancellation reason.')
                self.assertFalse(appointment.events.exists())
                self.post_action('status', appointment, {'status': Status.CANCELLED, 'cancellation_reason': ' Patient requested a later visit. '})
                appointment.refresh_from_db()
                self.assertEqual(appointment.status, Status.CANCELLED)
                self.assertEqual(appointment.cancellation_reason, 'Patient requested a later visit.')
                self.assertEqual(appointment.events.get().new_value, {
                    'status': Status.CANCELLED, 'cancellation_reason': appointment.cancellation_reason,
                })
        checked_in = self.make_appointment(Status.CHECKED_IN)
        self.assertContains(self.post_action('status', checked_in, {
            'status': Status.CANCELLED, 'cancellation_reason': 'A reason',
        }, follow=True), 'Cannot change an appointment from Checked in to Cancelled.')
        self.assertFalse(checked_in.events.exists())

    def test_no_show_is_prohibited_before_and_at_start_then_allowed(self):
        appointment = self.make_appointment(Status.CONFIRMED)
        self.client.force_login(self.provider)
        for now in (self.start - timedelta(seconds=1), self.start):
            with self.subTest(now=now), patch('scheduling.services.timezone.now', return_value=now):
                self.assertContains(
                    self.post_action('status', appointment, {'status': Status.NO_SHOW}, follow=True),
                    'only be recorded after the scheduled start time',
                )
        with patch('scheduling.services.timezone.now', return_value=self.start + timedelta(seconds=1)):
            self.post_action('status', appointment, {'status': Status.NO_SHOW})
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, Status.NO_SHOW)
        self.assertEqual(appointment.events.count(), 1)

    def test_provider_access_scope_and_front_desk_only_actions(self):
        own = self.make_appointment()
        other = self.make_appointment(Status.CONFIRMED, provider=self.other)
        slot = self.make_appointment(Status.AVAILABLE)
        self.client.force_login(self.provider)
        self.assertEqual(list(self.client.get(reverse('scheduling:appointment_list')).context['appointments']), [own])
        self.assertEqual(self.client.get(reverse('scheduling:appointment_detail', args=[other.pk])).status_code, 404)
        self.assertEqual(self.post_action('status', other, {'status': Status.CHECKED_IN}).status_code, 404)
        for status in (Status.CONFIRMED, Status.CANCELLED):
            self.assertEqual(self.post_action('status', own, {'status': status}).status_code, 403)
        for action, row, data in (
            ('book', slot, {'patient': self.patient.pk}), ('reassign', own, {'provider': self.other.pk}),
            ('archive', own, {}), ('restore', own, {}),
        ):
            with self.subTest(action=action):
                self.assertEqual(self.post_action(action, row, data).status_code, 403)
        self.assertFalse(AppointmentEvent.objects.exists())

    def test_reassignment_keeps_identity_status_patient_and_existing_history(self):
        slot = self.make_appointment(Status.AVAILABLE)
        book_appointment(actor=self.desk, appointment_id=slot.pk, patient_id=self.patient.pk)
        self.assertContains(self.post_action('reassign', slot, {'provider': self.other.pk}, follow=True), 'Appointment reassigned.')
        slot.refresh_from_db()
        self.assertEqual((slot.provider, slot.status, slot.patient, slot.starts_at), (
            self.other, Status.REQUESTED, self.patient, self.start,
        ))
        self.assertEqual(slot.events.count(), 2)
        event = slot.events.get(event_type=AppointmentEvent.Type.PROVIDER_REASSIGNED)
        self.assertEqual((event.actor, event.old_value, event.new_value), (
            self.desk, {'provider_id': self.provider.pk}, {'provider_id': self.other.pk},
        ))

    def test_reassignment_rejects_overlap_invalid_provider_and_ineligible_rows(self):
        appointment = self.make_appointment(Status.CONFIRMED)
        self.make_appointment(Status.AVAILABLE, provider=self.other)
        self.assertContains(self.post_action('reassign', appointment, {'provider': self.other.pk}, follow=True), 'overlaps another slot')
        self.assertContains(self.post_action('reassign', appointment, {'provider': self.desk.pk}, follow=True), 'with the Provider role')
        for row in (self.make_appointment(Status.CHECKED_IN), self.make_appointment(is_archived=True)):
            self.assertContains(self.post_action('reassign', row, {'provider': self.other.pk}, follow=True), 'Only non-archived requested or confirmed')
        appointment.refresh_from_db()
        self.assertEqual(appointment.provider, self.provider)
        self.assertFalse(AppointmentEvent.objects.exists())

    def test_archiving_keeps_history_and_capacity_and_restore_rechecks_overlap(self):
        slot = self.make_appointment(Status.AVAILABLE)
        book_appointment(actor=self.desk, appointment_id=slot.pk, patient_id=self.patient.pk)
        self.assertContains(self.post_action('archive', slot, follow=True), 'Appointment archived.')
        listing = reverse('scheduling:appointment_list')
        self.assertEqual(list(self.client.get(listing).context['appointments']), [])
        self.assertEqual(list(self.client.get(listing, {'archived': 1}).context['appointments']), [slot])
        create = reverse('scheduling:availability_create')
        self.assertContains(self.client.post(create, {
            'provider': self.provider.pk, 'starts_at': self.start.isoformat(), 'duration_minutes': 30,
        }), 'overlaps another slot')

        conflict = self.make_appointment(Status.AVAILABLE)
        self.assertContains(self.post_action('restore', slot, follow=True), 'overlaps another slot')
        slot.refresh_from_db()
        self.assertTrue(slot.is_archived)
        self.assertEqual(slot.events.count(), 2)
        conflict.delete()
        self.assertContains(self.post_action('restore', slot, follow=True), 'Appointment restored.')
        slot.refresh_from_db()
        self.assertFalse(slot.is_archived)
        self.assertEqual(list(slot.events.filter(event_type=AppointmentEvent.Type.ARCHIVE_CHANGED)
                              .order_by('pk').values_list('old_value', 'new_value')), [
            ({'is_archived': False}, {'is_archived': True}),
            ({'is_archived': True}, {'is_archived': False}),
        ])

    def test_terminal_restore_retains_history_without_reopening_capacity(self):
        terminal = self.make_appointment(Status.COMPLETED, is_archived=True)
        self.make_appointment(Status.AVAILABLE)
        self.assertContains(self.post_action('restore', terminal, follow=True), 'Appointment restored.')
        terminal.refresh_from_db()
        self.assertFalse(terminal.is_archived)
        self.assertEqual(terminal.status, Status.COMPLETED)

    def test_audit_failure_rolls_back_each_mutation(self):
        slot = self.make_appointment(Status.AVAILABLE)
        booked = self.make_appointment(starts_at=self.start + timedelta(hours=1))
        with patch('scheduling.services._record_event', side_effect=RuntimeError('audit failed')):
            for operation, args in (
                (book_appointment, {'appointment_id': slot.pk, 'patient_id': self.patient.pk}),
                (change_appointment_status, {'appointment_id': booked.pk, 'target': Status.CONFIRMED}),
                (reassign_appointment, {'appointment_id': booked.pk, 'provider_id': self.other.pk}),
                (set_booking_archived, {'appointment_id': booked.pk, 'archived': True}),
            ):
                with self.subTest(operation=operation), self.assertRaisesMessage(RuntimeError, 'audit failed'):
                    operation(actor=self.desk, **args)
        slot.refresh_from_db()
        booked.refresh_from_db()
        self.assertIsNone(slot.patient)
        self.assertEqual((slot.status, booked.status, booked.provider, booked.is_archived), (
            Status.AVAILABLE, Status.REQUESTED, self.provider, False,
        ))
        self.assertFalse(AppointmentEvent.objects.exists())

    def test_mutation_failure_creates_no_event_and_events_protect_history(self):
        slot = self.make_appointment(Status.AVAILABLE)
        with patch.object(Appointment, 'save', side_effect=IntegrityError('write failed')):
            with self.assertRaises(IntegrityError):
                book_appointment(actor=self.desk, appointment_id=slot.pk, patient_id=self.patient.pk)
        self.assertFalse(AppointmentEvent.objects.exists())
        book_appointment(actor=self.desk, appointment_id=slot.pk, patient_id=self.patient.pk)
        self.assertFalse(admin.site.is_registered(AppointmentEvent))
        for obj in (slot, self.desk):
            with self.subTest(obj=obj), self.assertRaises(ProtectedError):
                obj.delete()

    def test_anonymous_csrf_and_http_method_enforcement(self):
        slot = self.make_appointment(Status.AVAILABLE)
        booked = self.make_appointment()
        status = reverse('scheduling:appointment_status', args=[booked.pk])
        login = reverse('accounts:login')
        self.assertRedirects(Client().post(status), f'{login}?next={status}')
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.desk)
        for action in ('status', 'reassign', 'archive', 'restore'):
            url = reverse(f'scheduling:appointment_{action}', args=[booked.pk])
            self.assertEqual(client.get(url).status_code, 405)
            self.assertEqual(client.post(url).status_code, 403)
        book = reverse('scheduling:appointment_book', args=[slot.pk])
        self.assertContains(client.get(book), 'csrfmiddlewaretoken')
        self.assertFalse(AppointmentEvent.objects.exists())
        self.assertEqual(client.post(book, {'patient': self.patient.pk}).status_code, 403)
        self.assertEqual(client.post(book, {
            'patient': self.patient.pk, 'csrfmiddlewaretoken': client.cookies['csrftoken'].value,
        }).status_code, 200)
        # This fixture overlaps an existing booking, so a valid token reaches the capacity check.
        self.assertFalse(AppointmentEvent.objects.exists())
