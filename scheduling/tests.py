import os
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User

from .models import Patient


class PatientWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.front_desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.provider = User.objects.create_user('provider@example.com', role=User.Role.PROVIDER)
        cls.patient = Patient.objects.create(name='Jordan Vale', phone='020 555 0101')

    def setUp(self):
        self.client.force_login(self.front_desk)

    def test_front_desk_can_create_and_view_a_patient_without_email(self):
        response = self.client.post(reverse('scheduling:patient_create'), {
            'name': ' Avery Park ', 'phone': '020 555 0102', 'email': '',
        })
        patient = Patient.objects.get(name='Avery Park')
        detail = reverse('scheduling:patient_detail', args=[patient.pk])
        self.assertRedirects(response, detail)
        self.assertEqual(patient.phone, '020 555 0102')
        self.assertEqual(patient.email, '')
        self.assertIsNotNone(patient.created_at)
        self.assertIsNotNone(patient.updated_at)
        self.assertContains(self.client.get(detail), patient.phone)

    def test_front_desk_edits_the_existing_patient(self):
        edit = reverse('scheduling:patient_edit', args=[self.patient.pk])
        self.assertContains(self.client.get(edit), self.patient.name)
        response = self.client.post(edit, {
            'name': 'Jordan Vale', 'phone': '020 555 0199', 'email': 'jordan@example.com',
        })
        self.assertRedirects(response, reverse('scheduling:patient_detail', args=[self.patient.pk]))
        patient = Patient.objects.get(pk=self.patient.pk)
        self.assertEqual(Patient.objects.count(), 1)
        self.assertEqual(patient.phone, '020 555 0199')
        self.assertEqual(patient.email, 'jordan@example.com')
        self.assertEqual(patient.created_at, self.patient.created_at)
        self.assertGreater(patient.updated_at, self.patient.updated_at)

    def test_create_and_edit_validate_required_fields_lengths_and_email(self):
        response = self.client.post(reverse('scheduling:patient_create'), {
            'name': ' ', 'phone': '', 'email': 'invalid-email',
        })
        self.assertEqual(response.status_code, 200)
        form = response.context['form']
        self.assertFormError(form, 'name', 'This field is required.')
        self.assertFormError(form, 'phone', 'This field is required.')
        self.assertFormError(form, 'email', 'Enter a valid email address.')

        response = self.client.post(reverse('scheduling:patient_edit', args=[self.patient.pk]), {
            'name': 'A' * 151, 'phone': '0' * 31, 'email': '',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context['form'].errors), {'name', 'phone'})
        patient = Patient.objects.get(pk=self.patient.pk)
        self.assertEqual(Patient.objects.count(), 1)
        self.assertEqual((patient.name, patient.phone), (self.patient.name, self.patient.phone))

    def test_list_searches_name_and_phone_on_the_server(self):
        other = Patient.objects.create(name='Riley Chen', phone='020 555 0184')
        url = reverse('scheduling:patient_list')
        self.assertEqual(list(self.client.get(url).context['patients']), [self.patient, other])
        self.assertEqual(list(self.client.get(url, {'q': '  jOrDaN '}).context['patients']), [self.patient])
        self.assertEqual(list(self.client.get(url, {'q': '555 0184'}).context['patients']), [other])
        self.assertContains(self.client.get(url, {'q': 'no match'}), 'No patients match your search.')

    def test_clinic_routes_require_front_desk_for_reads_and_writes(self):
        routes = (
            reverse('scheduling:patient_list'),
            reverse('scheduling:patient_create'),
            reverse('scheduling:patient_detail', args=[self.patient.pk]),
            reverse('scheduling:patient_edit', args=[self.patient.pk]),
            reverse('scheduling:provider_list'),
        )
        anonymous = Client()
        self.client.force_login(self.provider)
        login = reverse('accounts:login')
        data = {'name': 'Forbidden Change', 'phone': '020 555 0105'}
        for url in routes:
            with self.subTest(url=url):
                self.assertRedirects(anonymous.get(url), f'{login}?next={url}')
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url, data).status_code, 403)
        self.assertEqual(anonymous.post(routes[1], data).status_code, 302)
        self.assertEqual(Patient.objects.count(), 1)
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.name, 'Jordan Vale')

    def test_patient_writes_require_post_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.front_desk)
        create = reverse('scheduling:patient_create')
        self.assertContains(client.get(create), 'csrfmiddlewaretoken')
        self.assertEqual(client.post(create, {'name': 'Avery Park', 'phone': '555 0102'}).status_code, 403)
        self.assertEqual(client.get(reverse('scheduling:patient_edit', args=[self.patient.pk])).status_code, 200)
        self.assertEqual(Patient.objects.count(), 1)

    def test_provider_directory_lists_only_provider_accounts(self):
        inactive = User.objects.create_user('inactive@example.com', role=User.Role.PROVIDER, is_active=False)
        response = self.client.get(reverse('scheduling:provider_list'))
        self.assertEqual(list(response.context['providers']), [inactive, self.provider])
        self.assertContains(response, 'Inactive')
        self.assertNotContains(response, self.front_desk.email)

    def test_admin_denies_provider_access_and_patient_deletion(self):
        admin = User.objects.create_superuser('admin@example.com')
        self.client.force_login(admin)
        change = reverse('admin:scheduling_patient_change', args=[self.patient.pk])
        delete = reverse('admin:scheduling_patient_delete', args=[self.patient.pk])
        self.assertEqual(self.client.get(change).status_code, 200)
        self.assertEqual(self.client.post(delete, {'post': 'yes'}).status_code, 403)
        self.assertTrue(Patient.objects.filter(pk=self.patient.pk).exists())

        provider_admin = User.objects.create_superuser('provider-admin@example.com', role=User.Role.PROVIDER)
        self.client.force_login(provider_admin)
        self.assertEqual(self.client.get(reverse('admin:scheduling_patient_changelist')).status_code, 403)
        self.assertEqual(self.client.get(change).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin:scheduling_patient_add')).status_code, 403)


class SeedDemoTests(TestCase):
    password = 'Test-only-demo-sign-in!123'

    def test_seed_creates_demo_records_once_and_preserves_existing_changes(self):
        output = StringIO()
        with patch.dict(os.environ, {'CLINIC_DEMO_PASSWORD': self.password}):
            call_command('seed_demo', stdout=output)

        self.assertEqual(User.objects.filter(role=User.Role.FRONT_DESK).count(), 1)
        self.assertEqual(User.objects.filter(role=User.Role.PROVIDER).count(), 3)
        self.assertEqual(Patient.objects.count(), 3)
        self.assertNotIn(self.password, output.getvalue())

        desk = User.objects.get(email='demo-desk@example.com')
        self.assertFalse(desk.is_staff)
        self.assertTrue(desk.check_password(self.password))
        patient = Patient.objects.get(email='demo-patient-priya.sharma@example.com')
        self.assertEqual(patient.name, 'Priya Sharma')
        self.assertTrue(User.objects.filter(
            email='demo-provider-ananya.rao@example.com', first_name='Ananya', last_name='Rao',
        ).exists())
        patient.phone = '+1 202-555-0199'
        patient.save()

        output = StringIO()
        with patch.dict(os.environ, {'CLINIC_DEMO_PASSWORD': 'Different-Test-only-password!321'}):
            call_command('seed_demo', stdout=output)
        self.assertIn('Created 0 demo accounts and 0 demo patients.', output.getvalue())
        desk.refresh_from_db()
        patient.refresh_from_db()
        self.assertTrue(desk.check_password(self.password))
        self.assertEqual(patient.phone, '+1 202-555-0199')

    def test_seed_requires_a_password_before_creating_records(self):
        with patch.dict(os.environ, {'CLINIC_DEMO_PASSWORD': ''}):
            with self.assertRaises(CommandError):
                call_command('seed_demo', stdout=StringIO())
        self.assertFalse(User.objects.exists())
        self.assertFalse(Patient.objects.exists())

    def test_seed_role_conflict_leaves_existing_data_and_rolls_back_new_rows(self):
        existing = User.objects.create_user('demo-provider-avery@example.com', role=User.Role.FRONT_DESK)
        with patch.dict(os.environ, {'CLINIC_DEMO_PASSWORD': self.password}):
            with self.assertRaisesMessage(CommandError, 'already exists with a different role'):
                call_command('seed_demo', stdout=StringIO())
        self.assertEqual(list(User.objects.all()), [existing])
        self.assertFalse(Patient.objects.exists())
