from django.utils.functional import SimpleLazyObject

from accounts.models import User

from .services import appointment_alerts_for


def appointment_alert_badge(request):
    user = getattr(request, 'user', None)
    if getattr(user, 'role', None) != User.Role.FRONT_DESK:
        return {}
    return {'alert_count': SimpleLazyObject(lambda: appointment_alerts_for(user).count())}
