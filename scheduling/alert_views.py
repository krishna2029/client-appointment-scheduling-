from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from accounts.models import User
from accounts.permissions import role_required

from .services import ALERT_FINAL_HOUR, appointment_alerts_for, dismiss_appointment_alert


@role_required(User.Role.FRONT_DESK)
@require_safe
def appointment_alert_list(request):
    now = timezone.now()
    alerts = list(appointment_alerts_for(request.user, now=now).select_related('patient', 'provider').order_by('starts_at', 'pk'))
    return render(request, 'scheduling/appointment_alerts.html', {
        'alerts': alerts, 'alert_count': len(alerts), 'urgent_before': now + ALERT_FINAL_HOUR,
    })


@role_required(User.Role.FRONT_DESK)
@require_POST
def appointment_alert_dismiss(request, pk):
    try:
        dismiss_appointment_alert(actor=request.user, appointment_id=pk)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    else:
        messages.success(request, 'Alert dismissed.')
    return redirect('scheduling:appointment_alert_list')
