from datetime import timedelta
from unittest.mock import patch

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import Appointment, AppointmentEvent, Patient, SupportingProvider, VisitNote
from .services import add_supporting_provider, remove_supporting_provider, save_visit_note


class CareTeamTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.scheduler = User.objects.create_user('scheduler@example.com', role=User.Role.PROVIDER)
        cls.supporter = User.objects.create_user('supporter@example.com', role=User.Role.PROVIDER)
        cls.other = User.objects.create_user('other@example.com', role=User.Role.PROVIDER)
        cls.patient = Patient.objects.create(name='Demo Patient', phone='202-555-0101')
        cls.appointment = Appointment.objects.create(
            provider=cls.scheduler, patient=cls.patient, status=Appointment.Status.CONFIRMED,
            starts_at=timezone.now() - timedelta(hours=1), duration_minutes=30,
        )

    def setUp(self):
        self.client.force_login(self.desk)

    def url(self, action, *args):
        return reverse(f'scheduling:{action}', args=[self.appointment.pk, *args])

    def assign(self, provider=None):
        add_supporting_provider(
            actor=self.desk, appointment_id=self.appointment.pk, provider_id=(provider or self.supporter).pk,
        )

    def test_front_desk_adds_and_removes_supporter_with_audit_history(self):
        response = self.client.post(self.url('supporting_provider_add'), {'provider': self.supporter.pk}, follow=True)
        self.assertContains(response, 'Supporting provider added.')
        self.assertEqual(list(self.appointment.supporting_providers.all()), [self.supporter])
        assignment = self.appointment.supporting_assignments.get()
        self.assertContains(response, self.supporter.email)
        response = self.client.post(self.url('supporting_provider_remove', self.supporter.pk), follow=True)
        self.assertContains(response, 'Supporting provider removed.')
        self.assertFalse(self.appointment.supporting_assignments.exists())
        self.assertEqual(Appointment.objects.count(), 1)
        audit = {'provider_id': self.supporter.pk, 'assigned_at': assignment.assigned_at.isoformat()}
        self.assertEqual(list(self.appointment.events.order_by('pk').values_list('event_type', 'actor_id', 'old_value', 'new_value')), [
            (AppointmentEvent.Type.SUPPORTING_PROVIDER_ADDED, self.desk.pk, None, audit),
            (AppointmentEvent.Type.SUPPORTING_PROVIDER_REMOVED, self.desk.pk, audit, None),
        ])

    def test_invalid_and_duplicate_assignments_are_rejected(self):
        self.assign()
        url = self.url('supporting_provider_add')
        for user, error in (
            (self.desk, 'Provider role'),
            (self.scheduler, 'cannot also be a supporting provider'),
            (self.supporter, 'already assigned'),
        ):
            with self.subTest(user=user):
                self.assertContains(self.client.post(url, {'provider': user.pk}, follow=True), error)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SupportingProvider.objects.create(appointment=self.appointment, provider=self.supporter)
        self.assertEqual(self.appointment.supporting_assignments.count(), 1)
        self.assertEqual(self.appointment.events.count(), 1)

    def test_care_team_changes_require_booked_slot_front_desk_post_and_csrf(self):
        self.assign()
        add = self.url('supporting_provider_add')
        remove = self.url('supporting_provider_remove', self.supporter.pk)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.desk)
        for url in (add, remove):
            self.assertEqual(client.get(url).status_code, 405)
            self.assertEqual(client.post(url).status_code, 403)
        self.client.force_login(self.scheduler)
        self.assertEqual(self.client.post(add, {'provider': self.other.pk}).status_code, 403)
        self.assertEqual(self.client.post(remove).status_code, 403)

        slot = Appointment.objects.create(provider=self.scheduler, starts_at=timezone.now(), duration_minutes=30)
        self.client.force_login(self.desk)
        self.assertEqual(self.client.post(reverse('scheduling:supporting_provider_add', args=[slot.pk]), {
            'provider': self.other.pk,
        }).status_code, 404)
        self.assertFalse(slot.supporting_assignments.exists())

    def test_visible_list_includes_scheduled_and_supported_bookings_once(self):
        self.assign()
        self.assign(self.other)
        own = Appointment.objects.create(
            provider=self.supporter, patient=self.patient, status=Appointment.Status.CONFIRMED,
            starts_at=self.appointment.starts_at + timedelta(days=1), duration_minutes=30,
        )
        self.client.force_login(self.supporter)
        response = self.client.get(reverse('scheduling:appointment_list'))
        self.assertEqual(list(response.context['appointments']), [self.appointment, own])
        self.assertContains(self.client.get(self.url('appointment_detail')), self.patient.name)
        self.assertEqual(self.client.get(self.url('availability_detail')).status_code, 404)

    def test_supporting_access_does_not_grant_status_or_archive_permissions(self):
        self.assign()
        self.client.force_login(self.supporter)
        response = self.client.get(self.url('appointment_detail'))
        self.assertEqual(response.context['status_actions'], [])
        self.assertFalse(response.context['can_cancel'])
        for status in (Appointment.Status.CONFIRMED, Appointment.Status.CANCELLED, Appointment.Status.CHECKED_IN,
                       Appointment.Status.COMPLETED, Appointment.Status.NO_SHOW):
            self.assertEqual(self.client.post(self.url('appointment_status'), {'status': status}).status_code, 404)
        for action in ('appointment_reassign', 'appointment_archive', 'appointment_restore'):
            self.assertEqual(self.client.post(self.url(action)).status_code, 403)
        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.status, Appointment.Status.CONFIRMED)
        self.assertFalse(self.appointment.is_archived)
        self.assertEqual(self.appointment.events.count(), 1)

    def test_supporting_assignment_does_not_reserve_the_supporters_availability(self):
        self.assign()
        self.client.force_login(self.supporter)
        response = self.client.post(reverse('scheduling:availability_create'), {
            'starts_at': self.appointment.starts_at.isoformat(), 'duration_minutes': 30,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Appointment.objects.filter(provider=self.supporter, status=Appointment.Status.AVAILABLE).exists())

    def test_reassignment_rejects_existing_supporter_until_explicitly_removed(self):
        self.assign()
        url = self.url('appointment_reassign')
        response = self.client.post(url, {'provider': self.supporter.pk}, follow=True)
        self.assertContains(response, 'Remove this provider from the supporting team')
        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.provider, self.scheduler)
        self.assertEqual(self.appointment.events.count(), 1)
        self.client.post(self.url('supporting_provider_remove', self.supporter.pk))
        self.assertContains(self.client.post(url, {'provider': self.supporter.pk}, follow=True), 'Appointment reassigned.')
        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.provider, self.supporter)
        self.assertFalse(self.appointment.supporting_assignments.exists())
        self.assertEqual(self.appointment.events.count(), 3)

    def test_providers_write_notes_and_only_author_can_edit(self):
        self.assign()
        add = self.url('visit_note_add')
        self.client.force_login(self.scheduler)
        self.client.post(add, {'content': 'Scheduling observation.'})
        first = self.appointment.visit_notes.get()
        self.client.force_login(self.supporter)
        self.assertContains(self.client.post(add, {'content': '  Supporting observation.  '}, follow=True), 'Visit note added.')
        second = self.appointment.visit_notes.get(author=self.supporter)
        self.assertEqual(second.content, 'Supporting observation.')
        self.assertEqual(self.client.post(self.url('visit_note_edit', first.pk), {'content': 'Invalid edit'}).status_code, 404)
        edit = self.url('visit_note_edit', second.pk)
        self.assertContains(self.client.get(edit), second.content)
        self.assertContains(self.client.post(edit, {'content': 'Revised observation.'}, follow=True), 'Visit note saved.')
        second.refresh_from_db()
        self.assertEqual(second.content, 'Revised observation.')
        self.assertEqual(list(self.appointment.visit_notes.all()), [first, second])
        added = self.appointment.events.filter(event_type=AppointmentEvent.Type.VISIT_NOTE_ADDED).order_by('pk').last()
        updated = self.appointment.events.get(event_type=AppointmentEvent.Type.VISIT_NOTE_UPDATED)
        self.assertEqual(updated.actor, self.supporter)
        self.assertEqual(updated.old_value, added.new_value)
        self.assertEqual(updated.new_value, {
            'note_id': second.pk, 'author_id': self.supporter.pk,
            'created_at': second.created_at.isoformat(), 'updated_at': second.updated_at.isoformat(),
        })
        self.assertGreater(second.updated_at, first.created_at)

    def test_blank_notes_are_rejected_by_the_form_and_service(self):
        self.client.force_login(self.scheduler)
        response = self.client.post(self.url('visit_note_add'), {'content': ' \n  '})
        self.assertContains(response, 'This field is required.')
        with self.assertRaisesMessage(ValidationError, 'Enter a visit note.'):
            save_visit_note(actor=self.scheduler, appointment_id=self.appointment.pk, content=' ')
        self.assertFalse(self.appointment.visit_notes.exists())
        self.assertFalse(self.appointment.events.exists())

    def test_front_desk_reads_chronological_notes_but_cannot_write_and_outsiders_cannot_read(self):
        self.assign()
        older = save_visit_note(actor=self.scheduler, appointment_id=self.appointment.pk, content='Earlier observation.')
        save_visit_note(actor=self.supporter, appointment_id=self.appointment.pk, content='Later observation.')
        response = self.client.get(self.url('appointment_detail'))
        self.assertContains(response, self.scheduler.email)
        self.assertContains(response, self.supporter.email)
        rendered = response.content.decode()
        self.assertLess(rendered.index('Earlier observation.'), rendered.index('Later observation.'))
        self.assertNotContains(response, 'Edit note')
        self.assertEqual(self.client.post(self.url('visit_note_add'), {'content': 'Desk note'}).status_code, 403)
        self.assertEqual(self.client.get(self.url('visit_note_edit', older.pk)).status_code, 403)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url('appointment_detail')).status_code, 404)
        self.assertEqual(self.client.post(self.url('visit_note_add'), {'content': 'Outsider note'}).status_code, 404)

    def test_removed_supporter_loses_edit_access_and_archived_notes_are_read_only(self):
        self.assign()
        note = save_visit_note(actor=self.supporter, appointment_id=self.appointment.pk, content='Preserved observation.')
        self.client.post(self.url('appointment_archive'))
        self.client.force_login(self.supporter)
        self.assertContains(self.client.get(self.url('appointment_detail')), 'Preserved observation.')
        self.assertEqual(self.client.post(self.url('visit_note_add'), {'content': 'Late note'}).status_code, 403)
        self.assertEqual(self.client.post(self.url('visit_note_edit', note.pk), {'content': 'Late edit'}).status_code, 403)
        self.client.force_login(self.desk)
        self.client.post(self.url('appointment_restore'))
        self.client.force_login(self.supporter)
        self.assertEqual(self.client.get(self.url('visit_note_edit', note.pk)).status_code, 200)
        self.client.force_login(self.desk)
        self.client.post(self.url('supporting_provider_remove', self.supporter.pk))
        self.client.force_login(self.supporter)
        self.assertEqual(self.client.post(self.url('visit_note_edit', note.pk), {'content': 'Removed edit'}).status_code, 404)
        self.client.force_login(self.desk)
        self.assertContains(self.client.get(self.url('appointment_detail')), 'Preserved observation.')

    def test_audit_failure_rolls_back_assignments_and_notes(self):
        self.assign()
        note = save_visit_note(actor=self.scheduler, appointment_id=self.appointment.pk, content='Original observation.')
        with patch('scheduling.services._record_event', side_effect=RuntimeError('audit failed')):
            for operation, params in (
                (add_supporting_provider, {'actor': self.desk, 'provider_id': self.other.pk}),
                (remove_supporting_provider, {'actor': self.desk, 'provider_id': self.supporter.pk}),
                (save_visit_note, {'actor': self.scheduler, 'content': 'New observation.'}),
                (save_visit_note, {'actor': self.scheduler, 'content': 'Revised observation.', 'note_id': note.pk}),
            ):
                with self.subTest(operation=operation), self.assertRaisesMessage(RuntimeError, 'audit failed'):
                    operation(appointment_id=self.appointment.pk, **params)
        note.refresh_from_db()
        self.assertEqual(note.content, 'Original observation.')
        self.assertEqual(self.appointment.visit_notes.count(), 1)
        self.assertEqual(list(self.appointment.supporting_providers.all()), [self.supporter])
        self.assertEqual(self.appointment.events.count(), 2)

    def test_note_references_are_protected_and_writes_require_csrf(self):
        note = save_visit_note(actor=self.scheduler, appointment_id=self.appointment.pk, content='Original observation.')
        self.assertFalse(admin.site.is_registered(VisitNote))
        self.assertFalse(admin.site.is_registered(SupportingProvider))
        for obj in (self.appointment, self.scheduler):
            with self.assertRaises(ProtectedError):
                obj.delete()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.scheduler)
        for url in (self.url('visit_note_add'), self.url('visit_note_edit', note.pk)):
            self.assertContains(client.get(url), 'csrfmiddlewaretoken')
            self.assertEqual(client.post(url, {'content': 'Invalid edit'}).status_code, 403)
