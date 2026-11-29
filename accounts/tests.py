from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import User


class AccountTests(TestCase):
    password = 'Test-only!clinic-password-19'

    def test_clinic_roles_authenticate_by_email_without_admin_access(self):
        for role in User.Role:
            with self.subTest(role=role):
                email = f'{role.value.lower()}@example.com'
                user = User.objects.create_user(email.upper(), self.password, role=role)
                self.assertEqual(user.email, email)
                self.assertEqual(user.role, role)
                self.assertNotEqual(user.password, self.password)
                self.assertEqual(authenticate(email=email.upper(), password=self.password), user)
                self.assertTrue(self.client.login(email=email, password=self.password))
                self.assertRedirects(self.client.get(reverse('admin:index')), '/admin/login/?next=/admin/')
                self.client.logout()

    def test_rejects_wrong_password_and_inactive_account(self):
        user = User.objects.create_user('provider@example.com', self.password, role=User.Role.PROVIDER)
        self.assertIsNone(authenticate(email=user.email, password='incorrect'))
        user.is_active = False
        user.save(update_fields=['is_active'])
        self.assertIsNone(authenticate(email=user.email, password=self.password))

    def test_duplicate_email_and_invalid_role_are_rejected(self):
        User.objects.create_user('provider@example.com', self.password, role=User.Role.PROVIDER)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user('PROVIDER@EXAMPLE.COM', self.password, role=User.Role.FRONT_DESK)
        with self.assertRaises(ValueError):
            User.objects.create_user('other@example.com', self.password, role='')
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create(email='other@example.com')

    def test_admin_can_create_and_edit_clinic_accounts(self):
        admin = User.objects.create_superuser('admin@example.com', self.password)
        self.assertEqual(admin.role, '')
        login = self.client.post(reverse('admin:login'), {
            'username': 'ADMIN@EXAMPLE.COM',
            'password': self.password,
            'next': reverse('admin:index'),
        })
        self.assertRedirects(login, reverse('admin:index'))

        add_url = reverse('admin:accounts_user_add')
        self.assertEqual(self.client.get(add_url).status_code, 200)
        for role in User.Role:
            with self.subTest(role=role):
                email = f'{role.value.lower()}@example.com'
                data = {'email': email.upper(), 'role': role, 'password1': self.password, 'password2': self.password}
                response = self.client.post(add_url, data)
                self.assertEqual(response.status_code, 302)
                user = User.objects.get(email=email)
                self.assertRedirects(response, reverse('admin:accounts_user_change', args=[user.pk]))
                self.assertEqual(user.role, role)
                self.assertTrue(user.check_password(self.password))
                self.assertFalse(user.is_staff)

                duplicate = self.client.post(add_url, data)
                self.assertFormError(duplicate.context['adminform'].form, 'email', 'User with this Email already exists.')

        user = User.objects.get(role=User.Role.PROVIDER)
        change_url = reverse('admin:accounts_user_change', args=[user.pk])
        response = self.client.post(change_url, {
            'email': 'UPDATED@EXAMPLE.COM',
            'role': User.Role.FRONT_DESK,
            'is_active': 'on',
            'date_joined_0': user.date_joined.date().isoformat(),
            'date_joined_1': user.date_joined.time().strftime('%H:%M:%S'),
            '_save': 'Save',
        })
        self.assertRedirects(response, reverse('admin:accounts_user_changelist'))
        user.refresh_from_db()
        self.assertEqual((user.email, user.role), ('updated@example.com', User.Role.FRONT_DESK))
