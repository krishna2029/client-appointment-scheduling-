from datetime import UTC, datetime, time

from django.utils import timezone


def local_midnight(day):
    return datetime.combine(day, time.min, tzinfo=timezone.get_current_timezone()).astimezone(UTC)
