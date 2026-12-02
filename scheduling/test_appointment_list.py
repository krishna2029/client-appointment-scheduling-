import re
from datetime import UTC, datetime, timedelta
from html import unescape
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import Appointment, Patient, SupportingProvider


class AppointmentListTests(TestCase):
    start = datetime(2030, 6, 12, 10, tzinfo=UTC)

    @classmethod
    def setUpTestData(cls):
        cls.desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.provider = User.objects.create_user('a@example.com', role=User.Role.PROVIDER, first_name='Zoe')
        cls.other = User.objects.create_user('z@example.com', role=User.Role.PROVIDER, first_name='alex')
        cls.unrelated = User.objects.create_user('private@example.com', role=User.Role.PROVIDER)
        cls.avery = Patient.objects.create(name='Avery & Team', phone='202-555-0101')
        cls.riley = Patient.objects.create(name='Riley Demo', phone='202-555-0102')

    def setUp(self):
        self.client.force_login(self.desk)
        self.url = reverse('scheduling:appointment_list')

    def appointment(self, **fields):
        defaults = {
            'patient': self.avery, 'provider': self.provider, 'status': Appointment.Status.CONFIRMED,
            'starts_at': self.start, 'duration_minutes': 30,
        }
        return Appointment.objects.create(**(defaults | fields))

    def assert_matches(self, response, expected, *, total=None):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['appointments']), expected)
        self.assertEqual(response.context['page_obj'].paginator.count, len(expected) if total is None else total)

    def test_case_insensitive_search_provider_and_status_filters(self):
        selected = self.appointment()
        different_provider = self.appointment(provider=self.other)
        different_status = self.appointment(status=Appointment.Status.REQUESTED)
        self.appointment(patient=self.riley)
        self.assert_matches(self.client.get(self.url, {'q': '  aVeRy  '}), [selected, different_provider, different_status])
        self.assert_matches(self.client.get(self.url, {'provider': self.other.pk}), [different_provider])
        self.assert_matches(self.client.get(self.url, {'status': Appointment.Status.REQUESTED}), [different_status])

    def test_combines_all_filters_and_excludes_rows_outside_the_date_range(self):
        selected = self.appointment()
        self.appointment(provider=self.other)
        self.appointment(patient=self.riley)
        self.appointment(status=Appointment.Status.REQUESTED)
        self.appointment(starts_at=self.start + timedelta(days=1))
        response = self.client.get(self.url, {
            'q': 'avery', 'provider': self.provider.pk, 'status': Appointment.Status.CONFIRMED,
            'start_date': '2030-06-12', 'end_date': '2030-06-12',
        })
        self.assert_matches(response, [selected])

    def test_date_range_includes_full_day_in_application_timezone(self):
        first_in_range = datetime(2026, 11, 1, 4, tzinfo=UTC)
        first_next_day = datetime(2026, 11, 2, 5, tzinfo=UTC)
        before = self.appointment(starts_at=first_in_range - timedelta(seconds=1))
        first = self.appointment(starts_at=first_in_range)
        last = self.appointment(starts_at=first_next_day - timedelta(microseconds=1))
        after = self.appointment(starts_at=first_next_day)
        with timezone.override(ZoneInfo('America/New_York')):
            self.assert_matches(self.client.get(self.url, {'start_date': '2026-11-01', 'end_date': '2026-11-01'}), [first, last])
            self.assert_matches(self.client.get(self.url, {'start_date': '2026-11-01'}), [first, last, after])
            self.assert_matches(self.client.get(self.url, {'end_date': '2026-11-01'}), [before, first, last])

    def test_all_sorts_use_a_stable_primary_key_tie_breaker(self):
        first = self.appointment(status=Appointment.Status.REQUESTED)
        second = self.appointment(provider=self.other, starts_at=self.start - timedelta(days=1))
        third = self.appointment(starts_at=self.start + timedelta(days=1))
        fourth = self.appointment()
        for sort, expected in {
            'date': [second, first, fourth, third], '-date': [third, first, fourth, second],
            'status': [second, third, fourth, first], '-status': [first, second, third, fourth],
            'provider': [second, first, third, fourth], '-provider': [first, third, fourth, second],
        }.items():
            with self.subTest(sort=sort):
                self.assert_matches(self.client.get(self.url, {'sort': sort}), expected)
        self.assert_matches(self.client.get(self.url), [second, first, fourth, third])

    def test_pagination_counts_matches_and_keeps_all_filter_parameters(self):
        matches = [self.appointment(is_archived=True) for _ in range(23)]
        self.appointment()
        self.appointment(patient=self.riley, is_archived=True)
        filters = {
            'q': 'Avery & Team', 'provider': str(self.provider.pk), 'status': Appointment.Status.CONFIRMED,
            'start_date': '2030-06-12', 'end_date': '2030-06-12', 'archived': '1', 'sort': '-provider',
        }
        first = self.client.get(self.url, filters)
        self.assert_matches(first, matches[:20], total=23)
        self.assertContains(first, '23 matching appointments')
        next_link = unescape(re.search(r'rel="next" href="([^"]+)"', first.content.decode())[1])
        self.assertEqual(parse_qs(urlsplit(next_link).query), {
            **{key: [value] for key, value in filters.items()}, 'page': ['2'],
        })
        second = self.client.get(self.url + next_link)
        self.assert_matches(second, matches[20:], total=23)
        self.assertContains(second, 'rel="prev"')
        self.assertNotContains(second, 'rel="next"')
        self.assertNotContains(second, 'name="page"')
        self.assertContains(second, f'href="{self.url}?archived=1">Clear filters', html=False)

    def test_invalid_page_numbers_use_paginator_fallbacks(self):
        matches = [self.appointment() for _ in range(21)]
        self.assert_matches(self.client.get(self.url, {'page': 'bad'}), matches[:20], total=21)
        self.assert_matches(self.client.get(self.url, {'page': '999'}), matches[20:], total=21)

    def test_invalid_filters_report_errors_and_return_no_results(self):
        self.appointment()
        for filters, field in (
            ({'provider': 'not-an-id'}, 'provider'), ({'provider': self.desk.pk}, 'provider'),
            ({'provider': '9' * 100}, 'provider'), ({'status': 'not-a-status'}, 'status'),
            ({'status': Appointment.Status.AVAILABLE}, 'status'), ({'start_date': '2030-02-30'}, 'start_date'),
            ({'end_date': 'bad'}, 'end_date'), ({'end_date': '9999-12-31'}, 'end_date'),
            ({'start_date': '2030-06-13', 'end_date': '2030-06-12'}, 'end_date'),
            ({'sort': 'patient__email'}, 'sort'), ({'archived': 'bad'}, 'archived'), ({'q': 'x' * 151}, 'q'),
        ):
            with self.subTest(filters=filters):
                response = self.client.get(self.url, filters)
                self.assert_matches(response, [])
                self.assertIn(field, response.context['filter_form'].errors)
                self.assertContains(response, 'Correct the filters to see appointments.')

    def test_empty_results_show_an_accurate_count(self):
        self.appointment()
        response = self.client.get(self.url, {'q': 'no match'})
        self.assert_matches(response, [])
        self.assertContains(response, '0 matching appointments')
        self.assertContains(response, 'No appointments match your filters.')

    def test_scoped_list_and_counts_include_supporters_and_exclude_unrelated_providers(self):
        scheduled = self.appointment()
        supported = self.appointment(provider=self.other)
        unrelated = self.appointment(provider=self.unrelated)
        SupportingProvider.objects.create(appointment=supported, provider=self.provider)
        SupportingProvider.objects.create(appointment=supported, provider=self.unrelated)
        self.assert_matches(self.client.get(self.url, {'q': 'avery'}), [scheduled, supported, unrelated])

        self.client.force_login(self.provider)
        response = self.client.get(self.url, {'q': 'avery'})
        self.assert_matches(response, [scheduled, supported])
        self.assertNotContains(response, self.unrelated.email)
        self.assert_matches(self.client.get(self.url, {'provider': self.other.pk}), [supported])
        self.assert_matches(self.client.get(self.url, {'provider': self.unrelated.pk}), [])
        self.assertEqual(self.client.post(reverse('scheduling:appointment_status', args=[supported.pk]), {
            'status': Appointment.Status.CHECKED_IN,
        }).status_code, 404)

    def test_archived_tab_is_scoped_and_active_filters_do_not_include_archived_rows(self):
        active = self.appointment()
        archived = self.appointment(provider=self.other, is_archived=True)
        self.appointment(provider=self.unrelated, is_archived=True)
        SupportingProvider.objects.create(appointment=archived, provider=self.provider)
        self.client.force_login(self.provider)
        self.assert_matches(self.client.get(self.url, {'q': 'avery'}), [active])
        self.assert_matches(self.client.get(self.url, {'archived': '1', 'q': 'avery'}), [archived])

    def test_rendering_a_page_uses_a_count_and_a_limited_select_without_n_plus_one_queries(self):
        for _ in range(21):
            self.appointment()
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.url)
        self.assertEqual(len(response.context['appointments']), 20)
        sql = [query['sql'] for query in queries.captured_queries]
        self.assertTrue(any('SELECT COUNT(' in query and 'scheduling_appointment' in query for query in sql))
        self.assertTrue(any('LIMIT 20' in query and 'scheduling_patient' in query and 'accounts_user' in query for query in sql))
        self.assertLessEqual(len(sql), 6)
