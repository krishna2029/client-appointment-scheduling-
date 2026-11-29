from django.shortcuts import redirect, render

from accounts.models import User
from accounts.permissions import role_required


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
def home(request):
    if request.user.role == User.Role.FRONT_DESK:
        return redirect('dashboard:front_desk')
    return redirect('dashboard:provider')


@role_required(User.Role.FRONT_DESK)
def front_desk(request):
    return render(request, 'dashboard/front_desk.html')


@role_required(User.Role.PROVIDER)
def provider(request):
    return render(request, 'dashboard/provider.html')
