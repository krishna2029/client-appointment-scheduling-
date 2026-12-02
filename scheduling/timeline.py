from accounts.models import User

from .models import Appointment, AppointmentEvent


EventType = AppointmentEvent.Type
STATUS_LABELS = dict(Appointment.Status.choices)


def appointment_timeline(appointment):
    events = list(appointment.events.select_related('actor').order_by('created_at', 'pk'))
    user_ids = {
        payload[field]
        for event in events
        for payload in (event.old_value or {}, event.new_value or {})
        for field in ('provider_id', 'author_id')
        if field in payload
    }
    users = User.objects.in_bulk(user_ids)
    return [(event, _describe(event, users)) for event in events]


def _user_label(users, user_id, kind):
    user = users.get(user_id)
    if user is None:
        return f'{kind} #{user_id}'
    return user.get_full_name() or user.email


def _describe(event, users):
    old, new = event.old_value or {}, event.new_value or {}
    if event.event_type == EventType.STATUS_CHANGED:
        before = STATUS_LABELS.get(old.get('status'), old.get('status', 'Unknown'))
        after = STATUS_LABELS.get(new.get('status'), new.get('status', 'Unknown'))
        return f'{before} → {after}'
    if event.event_type == EventType.PROVIDER_REASSIGNED:
        before = _user_label(users, old.get('provider_id'), 'Provider')
        after = _user_label(users, new.get('provider_id'), 'Provider')
        return f'{before} → {after}'
    if event.event_type in (EventType.SUPPORTING_PROVIDER_ADDED, EventType.SUPPORTING_PROVIDER_REMOVED):
        return _user_label(users, (new or old).get('provider_id'), 'Provider')
    if event.event_type in (EventType.VISIT_NOTE_ADDED, EventType.VISIT_NOTE_UPDATED):
        author = _user_label(users, new.get('author_id', event.actor_id), 'Author')
        return f'Note #{new.get("note_id")} by {author}'
    if event.event_type == EventType.ARCHIVE_CHANGED:
        return 'Appointment archived.' if new.get('is_archived') else 'Appointment restored.'
    return ''
