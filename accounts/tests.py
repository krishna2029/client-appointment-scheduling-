from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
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


class ClinicAuthenticationTests(TestCase):
    password = 'Test-only!clinic-password-19'

    @classmethod
    def setUpTestData(cls):
        cls.front_desk = User.objects.create_user(
            'desk@example.com', cls.password, role=User.Role.FRONT_DESK,
        )
        cls.provider = User.objects.create_user(
            'provider@example.com', cls.password, role=User.Role.PROVIDER,
        )

    def test_valid_email_login_redirects_each_role_to_its_dashboard(self):
        for user, dashboard in (
            (self.front_desk, 'dashboard:front_desk'),
            (self.provider, 'dashboard:provider'),
        ):
            with self.subTest(role=user.role):
                client = Client()
                response = client.post(reverse('accounts:login'), {
                    'username': user.email.upper(), 'password': self.password,
                }, follow=True)
                self.assertEqual(response.redirect_chain, [
                    (reverse('dashboard:home'), 302), (reverse(dashboard), 302),
                ])
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.wsgi_request.user, user)

    def test_invalid_credentials_show_an_error_without_signing_in(self):
        for email, password in (
            (self.front_desk.email, 'incorrect'), ('missing@example.com', self.password),
        ):
            with self.subTest(email=email):
                response = self.client.post(reverse('accounts:login'), {
                    'username': email, 'password': password,
                })
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Please enter a correct email and password')
                self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_anonymous_users_are_sent_to_login(self):
        for page in ('dashboard:home', 'dashboard:front_desk', 'dashboard:provider'):
            with self.subTest(page=page):
                url = reverse(page)
                response = self.client.get(url)
                self.assertRedirects(response, f'{reverse("accounts:login")}?next={url}')

    def test_login_preserves_a_same_site_destination(self):
        url = reverse('dashboard:provider')
        login = reverse('accounts:login')
        response = self.client.get(login, {'next': url})
        self.assertContains(response, f'<input type="hidden" name="next" value="{url}">', html=True)
        response = self.client.post(login, {
            'username': self.provider.email, 'password': self.password, 'next': url,
        })
        self.assertRedirects(response, url)

    def test_login_uses_the_default_destination_for_an_external_next_url(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': self.provider.email, 'password': self.password, 'next': 'https://example.invalid/',
        })
        self.assertRedirects(response, reverse('dashboard:home'), fetch_redirect_response=False)

    def test_cross_role_access_is_forbidden_even_after_login_with_next(self):
        for user, page in (
            (self.front_desk, 'dashboard:provider'), (self.provider, 'dashboard:front_desk'),
        ):
            with self.subTest(role=user.role):
                client = Client()
                url = reverse(page)
                response = client.post(reverse('accounts:login'), {
                    'username': user.email, 'password': self.password, 'next': url,
                }, follow=True)
                self.assertEqual(response.redirect_chain, [(url, 302)])
                self.assertContains(response, 'Access denied', status_code=403)
                self.assertEqual(client.get(url).status_code, 403)

    def test_superuser_without_a_clinic_role_is_forbidden(self):
        admin = User.objects.create_superuser('admin@example.com', self.password)
        self.client.force_login(admin)
        for page in ('dashboard:home', 'dashboard:front_desk', 'dashboard:provider'):
            with self.subTest(page=page):
                self.assertEqual(self.client.get(reverse(page)).status_code, 403)

    def test_login_and_logout_require_csrf_and_get_cannot_log_out(self):
        client = Client(enforce_csrf_checks=True)
        login = reverse('accounts:login')
        logout = reverse('accounts:logout')
        dashboard = reverse('dashboard:provider')
        credentials = {'username': self.provider.email, 'password': self.password}

        self.assertEqual(client.post(login, credentials).status_code, 403)
        self.assertContains(client.get(login), 'csrfmiddlewaretoken')
        response = client.post(login, {**credentials, 'csrfmiddlewaretoken': client.cookies['csrftoken'].value})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(client.get(dashboard).status_code, 200)

        self.assertEqual(client.get(logout).status_code, 405)
        self.assertEqual(client.post(logout).status_code, 403)
        self.assertContains(client.get(dashboard), 'Sign out')
        response = client.post(logout, {'csrfmiddlewaretoken': client.cookies['csrftoken'].value})
        self.assertRedirects(response, login)
        self.assertRedirects(client.get(dashboard), f'{login}?next={dashboard}')
