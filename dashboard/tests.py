from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from scheduling.models import Appointment, Patient, SupportingProvider

from .analytics import dashboard_report


Status = Appointment.Status


class DashboardAnalyticsTests(TestCase):
    now = datetime(2030, 6, 12, 10, tzinfo=UTC)

    @classmethod
    def setUpTestData(cls):
        cls.desk = User.objects.create_user('desk@example.com', role=User.Role.FRONT_DESK)
        cls.provider = User.objects.create_user('scheduler@example.com', role=User.Role.PROVIDER)
        cls.other = User.objects.create_user('support@example.com', role=User.Role.PROVIDER)
        cls.outside = User.objects.create_user('outside@example.com', role=User.Role.PROVIDER)
        cls.patient = Patient.objects.create(name='Demo Patient', phone='202-555-0101')
        cls.other_patient = Patient.objects.create(name='Second Demo Patient', phone='202-555-0102')

    def appointment(self, status, **fields):
        defaults = {
            'patient': self.patient if status != Status.AVAILABLE else None, 'provider': self.provider,
            'starts_at': self.now, 'duration_minutes': 30, 'status': status,
        }
        return Appointment.objects.create(**(defaults | fields))

    def test_clinic_kpis_and_current_week_breakdowns_include_expected_records(self):
        self.appointment(Status.CHECKED_IN)
        self.appointment(Status.CHECKED_IN, provider=self.other)
        self.appointment(Status.CHECKED_IN, patient=self.other_patient, is_archived=True)
        self.appointment(Status.NO_SHOW, is_archived=True)
        self.appointment(Status.CANCELLED)
        self.appointment(Status.CONFIRMED, starts_at=self.now)
        self.appointment(Status.CONFIRMED, starts_at=self.now + timedelta(minutes=1))
        self.appointment(Status.CONFIRMED, starts_at=self.now + timedelta(days=1), is_archived=True)
        self.appointment(Status.AVAILABLE)
        report = dashboard_report(self.desk, now=self.now)
        self.assertEqual(report['kpis'], {'today': 5, 'checked_in': 1, 'no_shows': 1, 'upcoming': 1})
        self.assertEqual(dict(report['by_provider']), {self.provider.email: 7, self.other.email: 1})
        self.assertEqual(dict(report['by_status']), {'Checked in': 3, 'No show': 1, 'Cancelled': 1, 'Confirmed': 3})
        self.assertEqual(report['weekly_rates'][-1][1], 25.0)

    def test_today_and_week_follow_clinic_midnight_and_monday_boundaries(self):
        start = datetime(2030, 6, 9, 18, 30, tzinfo=UTC)  # Monday midnight in Kolkata.
        self.appointment(Status.NO_SHOW, starts_at=start - timedelta(microseconds=1))
        self.appointment(Status.NO_SHOW, starts_at=start)
        self.appointment(Status.COMPLETED, starts_at=start + timedelta(days=1, microseconds=-1))
        self.appointment(Status.REQUESTED, starts_at=start + timedelta(days=1))
        self.appointment(Status.NO_SHOW, starts_at=start + timedelta(weeks=1))
        with timezone.override('Asia/Kolkata'):
            report = dashboard_report(self.desk, now=start + timedelta(hours=1))
        self.assertEqual(report['today'].isoformat(), '2030-06-10')
        self.assertEqual(report['week_start'].isoformat(), '2030-06-10')
        self.assertEqual(report['kpis']['today'], 2)
        self.assertEqual(report['kpis']['no_shows'], 1)
        self.assertEqual([rate for _, rate in report['weekly_rates'][-2:]], [100.0, 50.0])

    def test_eight_weeks_report_null_for_empty_weeks_and_zero_for_completed_outcomes(self):
        monday = datetime(2030, 6, 10, tzinfo=UTC)
        self.appointment(Status.NO_SHOW, starts_at=monday - timedelta(weeks=8))
        self.appointment(Status.NO_SHOW, starts_at=monday - timedelta(weeks=7), is_archived=True)
        self.appointment(Status.COMPLETED, starts_at=monday - timedelta(weeks=7))
        self.appointment(Status.COMPLETED, starts_at=monday - timedelta(weeks=5))
        self.appointment(Status.CANCELLED, starts_at=monday - timedelta(weeks=1))
        self.appointment(Status.REQUESTED, starts_at=monday)
        self.appointment(Status.NO_SHOW, starts_at=monday + timedelta(weeks=1))
        report = dashboard_report(self.desk, now=self.now)
        self.assertEqual(len(report['weekly_rates']), 8)
        self.assertEqual(report['weekly_rates'][0][0], (monday - timedelta(weeks=7)).date())
        self.assertEqual([rate for _, rate in report['weekly_rates']], [50.0, None, 0.0, None, None, None, None, None])

    def test_provider_metrics_include_supported_rows_without_join_duplicates(self):
        scheduled = self.appointment(Status.COMPLETED)
        supported = self.appointment(Status.NO_SHOW, provider=self.other, is_archived=True)
        self.appointment(Status.NO_SHOW, provider=self.outside)
        SupportingProvider.objects.create(appointment=scheduled, provider=self.other)
        SupportingProvider.objects.create(appointment=scheduled, provider=self.outside)
        SupportingProvider.objects.create(appointment=supported, provider=self.provider)
        SupportingProvider.objects.create(appointment=supported, provider=self.outside)
        report = dashboard_report(self.provider, now=self.now)
        self.assertEqual(report['kpis'], {'today': 1, 'checked_in': 0, 'no_shows': 1, 'upcoming': 0})
        self.assertEqual(dict(report['by_provider']), {self.provider.email: 1, self.other.email: 1})
        self.assertEqual(report['weekly_rates'][-1][1], 50.0)

    def test_empty_dashboard_and_role_protection(self):
        self.client.force_login(self.provider)
        response = self.client.get(reverse('dashboard:provider'))
        self.assertContains(response, 'No bookings this week.')
        self.assertContains(response, 'No eligible outcomes in these eight weeks.')
        self.assertEqual(response.context['kpis'], {'today': 0, 'checked_in': 0, 'no_shows': 0, 'upcoming': 0})
        self.assertEqual(self.client.get(reverse('dashboard:front_desk')).status_code, 403)

    def test_chart_serialization_escapes_provider_text_and_preserves_nulls(self):
        self.provider.first_name = '</script><strong>Demo</strong>'
        self.provider.save(update_fields=['first_name'])
        self.appointment(Status.COMPLETED)
        self.client.force_login(self.desk)
        with patch('dashboard.analytics.timezone', wraps=timezone, **{'now.return_value': self.now}):
            response = self.client.get(reverse('dashboard:front_desk'))
        self.assertContains(response, '<script id="dashboard-chart-data" type="application/json">')
        self.assertContains(response, r'\u003C/script\u003E')
        self.assertContains(response, 'null')
        self.assertNotContains(response, '</script><strong>Demo</strong>')
