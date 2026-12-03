from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User

from .models import Appointment, Patient
from .services import save_availability


class AvailabilityTests(TestCase):
    start = datetime(2030, 6, 12, 10, tzinfo=ZoneInfo('Asia/Kolkata'))

    @classmethod
    def setUpTestData(cls):
        cls.desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.provider = User.objects.create_user('provider@example.com', role=User.Role.PROVIDER)
        cls.other = User.objects.create_user('other@example.com', role=User.Role.PROVIDER)
        cls.patient = Patient.objects.create(name='Demo Patient', phone='202-555-0101')

    def setUp(self):
        self.client.force_login(self.desk)

    def slot(self, **fields):
        defaults = {'provider': self.provider, 'starts_at': self.start, 'duration_minutes': 30}
        return Appointment.objects.create(**(defaults | fields))

    def data(self, **fields):
        defaults = {'provider': self.provider.pk, 'starts_at': '2030-06-12T10:00', 'duration_minutes': 30}
        return defaults | fields

    def test_front_desk_creates_an_available_slot_and_can_view_it(self):
        response = self.client.post(reverse('scheduling:availability_create'), self.data())
        slot = Appointment.objects.get()
        self.assertRedirects(response, reverse('scheduling:availability_detail', args=[slot.pk]))
        self.assertEqual(slot.provider, self.provider)
        self.assertEqual(slot.status, Appointment.Status.AVAILABLE)
        self.assertIsNone(slot.patient)
        self.assertFalse(slot.is_archived)
        self.assertEqual(slot.starts_at, self.start)
        self.assertEqual(slot.starts_at, datetime(2030, 6, 12, 4, 30, tzinfo=UTC))
        self.assertEqual(slot.ends_at, self.start + timedelta(minutes=30))
        self.assertContains(self.client.get(response.url), '12 Jun 2030, 10:00:00 IST')

    def test_provider_can_create_slot_without_supplying_provider_id(self):
        self.client.force_login(self.provider)
        response = self.client.post(reverse('scheduling:availability_create'), {
            'starts_at': '2030-06-12T10:00+05:30', 'duration_minutes': 30,
        })
        slot = Appointment.objects.get()
        self.assertRedirects(response, reverse('scheduling:availability_detail', args=[slot.pk]))
        self.assertEqual(slot.provider, self.provider)
        self.assertEqual(slot.starts_at, self.start)

    def test_provider_cannot_create_for_someone_else_even_through_service(self):
        self.client.force_login(self.provider)
        response = self.client.post(reverse('scheduling:availability_create'), self.data(provider=self.other.pk))
        self.assertIn('provider', response.context['form'].errors)
        with self.assertRaises(PermissionDenied):
            save_availability(actor=self.provider, provider_id=self.other.pk, starts_at=self.start, duration_minutes=30)
        self.assertFalse(Appointment.objects.exists())

    def test_provider_can_only_list_view_or_mutate_own_slots(self):
        own_slot = self.slot()
        other_slot = self.slot(provider=self.other)
        self.client.force_login(self.provider)
        response = self.client.get(reverse('scheduling:availability_list'))
        self.assertEqual(list(response.context['slots']), [own_slot])
        for action in ('detail', 'edit', 'archive', 'restore'):
            with self.subTest(action=action):
                url = reverse(f'scheduling:availability_{action}', args=[other_slot.pk])
                method = self.client.get if action == 'detail' else self.client.post
                self.assertEqual(method(url, self.data() if action == 'edit' else {}).status_code, 404)
        other_slot.refresh_from_db()
        self.assertFalse(other_slot.is_archived)

    def test_front_desk_cannot_select_a_non_provider_or_missing_account(self):
        for provider_id in (self.desk.pk, self.other.pk + 1000):
            with self.subTest(provider_id=provider_id):
                response = self.client.post(reverse('scheduling:availability_create'), self.data(provider=provider_id))
                self.assertIn('provider', response.context['form'].errors)
        self.assertFalse(Appointment.objects.exists())

    def test_invalid_times_and_durations_cannot_create_slots(self):
        for fields, error_field in (
            ({'starts_at': '2030-02-30T10:00'}, 'starts_at'),
            ({'starts_at': '2030-06-12T25:00'}, 'starts_at'),
            ({'starts_at': '9999-12-31T23:59'}, '__all__'),
            ({'duration_minutes': 0}, 'duration_minutes'),
            ({'duration_minutes': -1}, 'duration_minutes'),
            ({'duration_minutes': '1.5'}, 'duration_minutes'),
        ):
            with self.subTest(fields=fields):
                response = self.client.post(reverse('scheduling:availability_create'), self.data(**fields))
                self.assertIn(error_field, response.context['form'].errors)
        self.assertFalse(Appointment.objects.exists())

    def test_overlap_is_rejected_but_adjacent_and_different_provider_slots_are_allowed(self):
        self.slot()
        create = reverse('scheduling:availability_create')
        for starts_at in ('2030-06-12T09:45', '2030-06-12T10:00', '2030-06-12T10:15'):
            with self.subTest(starts_at=starts_at):
                response = self.client.post(create, self.data(starts_at=starts_at))
                self.assertContains(response, 'overlaps another slot')
        for fields in ({'starts_at': '2030-06-12T09:30'}, {'starts_at': '2030-06-12T10:30'}, {'provider': self.other.pk}):
            with self.subTest(fields=fields):
                self.assertEqual(self.client.post(create, self.data(**fields)).status_code, 302)
        self.assertEqual(Appointment.objects.count(), 4)

    def test_archived_active_bookings_reserve_capacity_but_terminal_bookings_do_not(self):
        booking = self.slot(status=Appointment.Status.CONFIRMED, patient=self.patient, is_archived=True)
        create = reverse('scheduling:availability_create')
        self.assertContains(self.client.post(create, self.data()), 'overlaps another slot')
        Appointment.objects.filter(pk=booking.pk).update(status=Appointment.Status.COMPLETED)
        self.assertEqual(self.client.post(create, self.data()).status_code, 302)

    def test_provider_edits_own_unbooked_slot_without_self_collision(self):
        slot = self.slot()
        self.client.force_login(self.provider)
        edit = reverse('scheduling:availability_edit', args=[slot.pk])
        self.assertContains(self.client.get(edit), '2030-06-12T10:00:00')
        response = self.client.post(edit, self.data(starts_at='2030-06-12T10:05'))
        self.assertRedirects(response, reverse('scheduling:availability_detail', args=[slot.pk]))
        slot.refresh_from_db()
        self.assertEqual(slot.starts_at, self.start + timedelta(minutes=5))
        self.assertEqual(Appointment.objects.count(), 1)

    def test_front_desk_edit_revalidates_a_new_providers_calendar(self):
        slot = self.slot()
        self.slot(provider=self.other)
        edit = reverse('scheduling:availability_edit', args=[slot.pk])
        self.assertContains(self.client.post(edit, self.data(provider=self.other.pk)), 'overlaps another slot')
        slot.refresh_from_db()
        self.assertEqual(slot.provider, self.provider)
        self.assertEqual(self.client.post(edit, self.data(provider=self.other.pk, starts_at='2030-06-12T10:30')).status_code, 302)
        slot.refresh_from_db()
        self.assertEqual(slot.provider, self.other)

    def test_booked_rows_are_outside_the_availability_routes(self):
        booking = self.slot(status=Appointment.Status.REQUESTED, patient=self.patient)
        for user in (self.desk, self.provider):
            self.client.force_login(user)
            for action in ('edit', 'archive', 'restore'):
                with self.subTest(user=user, action=action):
                    url = reverse(f'scheduling:availability_{action}', args=[booking.pk])
                    self.assertEqual(self.client.post(url, self.data()).status_code, 404)
        booking.refresh_from_db()
        self.assertEqual(booking.starts_at, self.start)
        self.assertEqual(booking.patient, self.patient)
        self.assertFalse(booking.is_archived)

    def test_archive_hides_slot_and_restore_reuses_original_row(self):
        self.client.force_login(self.provider)
        slot = self.slot()
        detail = reverse('scheduling:availability_detail', args=[slot.pk])
        listing = reverse('scheduling:availability_list')
        self.assertRedirects(self.client.post(reverse('scheduling:availability_archive', args=[slot.pk])), detail)
        self.assertEqual(list(self.client.get(listing).context['slots']), [])
        self.assertEqual(list(self.client.get(listing, {'archived': '1'}).context['slots']), [slot])
        self.assertRedirects(self.client.post(reverse('scheduling:availability_restore', args=[slot.pk])), detail)
        slot.refresh_from_db()
        self.assertFalse(slot.is_archived)
        self.assertEqual(list(self.client.get(listing).context['slots']), [slot])
        self.assertEqual(Appointment.objects.count(), 1)

    def test_restore_rejects_a_collision_and_keeps_slot_archived(self):
        archived = self.slot(is_archived=True)
        self.assertEqual(self.client.post(reverse('scheduling:availability_create'), self.data()).status_code, 302)
        response = self.client.post(reverse('scheduling:availability_restore', args=[archived.pk]))
        self.assertContains(response, 'overlaps another slot', status_code=409)
        archived.refresh_from_db()
        self.assertTrue(archived.is_archived)

    def test_anonymous_access_redirects_and_writes_require_csrf(self):
        slot = self.slot()
        create = reverse('scheduling:availability_create')
        archive = reverse('scheduling:availability_archive', args=[slot.pk])
        anonymous = Client()
        login = reverse('accounts:login')
        self.assertRedirects(anonymous.get(create), f'{login}?next={create}')
        self.assertRedirects(anonymous.post(archive), f'{login}?next={archive}')

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.desk)
        self.assertContains(client.get(create), 'csrfmiddlewaretoken')
        self.assertEqual(client.post(create, self.data()).status_code, 403)
        self.assertEqual(client.get(archive).status_code, 405)
        self.assertEqual(client.post(archive).status_code, 403)
        response = client.post(archive, {'csrfmiddlewaretoken': client.cookies['csrftoken'].value})
        self.assertEqual(response.status_code, 302)
        slot.refresh_from_db()
        self.assertTrue(slot.is_archived)

    def test_database_rejects_invalid_status_patient_pairs_and_nonpositive_duration(self):
        for fields in (
            {'status': 'UNKNOWN'}, {'status': 'UNKNOWN', 'patient': self.patient},
            {'status': Appointment.Status.AVAILABLE, 'patient': self.patient},
            {'status': Appointment.Status.REQUESTED}, {'duration_minutes': 0},
        ):
            with self.subTest(fields=fields), self.assertRaises(IntegrityError), transaction.atomic():
                self.slot(**fields)

    def test_provider_and_patient_cannot_be_deleted_while_referenced(self):
        self.slot(status=Appointment.Status.REQUESTED, patient=self.patient)
        for record in (self.provider, self.patient):
            with self.subTest(record=record), self.assertRaises(ProtectedError):
                record.delete()
