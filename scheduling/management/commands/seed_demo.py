import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from scheduling.models import Patient


DEMO_ACCOUNTS = (
    ('demo-desk@example.com', 'Jordan', 'Reed', User.Role.FRONT_DESK),
    ('demo-provider-avery@example.com', 'Avery', 'Morgan', User.Role.PROVIDER),
    ('demo-provider-riley@example.com', 'Riley', 'Chen', User.Role.PROVIDER),
)

DEMO_PATIENTS = (
    ('demo-patient-casey@example.com', 'Casey Bell', '+1 202-555-0101'),
    ('demo-patient-ellis@example.com', 'Ellis Park', '+1 202-555-0102'),
    ('demo-patient-sam@example.com', 'Sam River', '+1 202-555-0103'),
)


class Command(BaseCommand):
    help = 'Create synthetic demo accounts and patients. Set CLINIC_DEMO_PASSWORD before running.'

    @transaction.atomic
    def handle(self, *args, **options):
        password = os.environ.get('CLINIC_DEMO_PASSWORD')
        if not password:
            raise CommandError('Set CLINIC_DEMO_PASSWORD to a demo-only password before running this command.')
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError(' '.join(error.messages)) from error

        accounts_created = 0
        for email, first_name, last_name, role in DEMO_ACCOUNTS:
            user = User.objects.select_for_update().filter(email=email).first()
            if user is None:
                User.objects.create_user(email, password, role=role, first_name=first_name, last_name=last_name)
                accounts_created += 1
            elif user.role != role:
                raise CommandError(f'{email} already exists with a different role. Seed changes rolled back.')

        patients_created = 0
        for email, name, phone in DEMO_PATIENTS:
            if not Patient.objects.filter(email=email).exists():
                Patient.objects.create(email=email, name=name, phone=phone)
                patients_created += 1

        self.stdout.write(self.style.SUCCESS(f'Created {accounts_created} demo accounts and {patients_created} demo patients.'))
