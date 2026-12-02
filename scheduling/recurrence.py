from datetime import UTC, datetime, timedelta

from django.core.exceptions import ValidationError
from django.forms.utils import from_current_timezone


MAX_GENERATION_DAYS = 93
MAX_GENERATION_SLOTS = 500


def recurring_slot_starts(*, start_date, end_date, weekdays, blocks, duration_minutes):
    day_count = (end_date - start_date).days + 1
    if day_count < 1:
        raise ValidationError('End date must be on or after the start date.')
    if day_count > MAX_GENERATION_DAYS:
        raise ValidationError(f'Choose a range of {MAX_GENERATION_DAYS} days or fewer.')
    if not 1 <= duration_minutes <= 1439:
        raise ValidationError('Enter a slot duration between 1 and 1439 minutes.')

    duration = timedelta(minutes=duration_minutes)
    candidates = []
    try:
        for offset in range(day_count):
            day = start_date + timedelta(days=offset)
            if day.weekday() not in weekdays:
                continue
            for block_start, block_end in blocks:
                starts_at = datetime.combine(day, block_start)
                limit = datetime.combine(day, block_end)
                utc_start = from_current_timezone(starts_at).astimezone(UTC)
                from_current_timezone(limit).astimezone(UTC)
                while limit - starts_at >= duration:
                    ends_at = starts_at + duration
                    utc_end = from_current_timezone(ends_at).astimezone(UTC)
                    if utc_end - utc_start != duration:
                        raise ValidationError(f'A slot on {day} crosses a clock change. Adjust the time block.')
                    candidates.append(utc_start)
                    if len(candidates) > MAX_GENERATION_SLOTS:
                        raise ValidationError(f'Generate at most {MAX_GENERATION_SLOTS} complete slots per request.')
                    starts_at, utc_start = ends_at, utc_end
    except OverflowError as error:
        raise ValidationError('A time block falls outside the supported date range.') from error
    if not candidates:
        raise ValidationError('No complete slots fit the selected weekdays, dates and working time blocks.')
    return candidates
