from django.shortcuts import redirect, render

from accounts.models import User
from accounts.permissions import role_required

from .analytics import dashboard_report


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
def home(request):
    if request.user.role == User.Role.FRONT_DESK:
        return redirect('dashboard:front_desk')
    return redirect('dashboard:provider')


@role_required(User.Role.FRONT_DESK)
def front_desk(request):
    return render(request, 'dashboard/analytics.html', {
        'heading': 'Front desk dashboard', **dashboard_report(request.user),
    })


@role_required(User.Role.PROVIDER)
def provider(request):
    return render(request, 'dashboard/analytics.html', {
        'heading': 'Provider dashboard', **dashboard_report(request.user),
    })
