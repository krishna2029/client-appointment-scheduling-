from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Redirect anonymous users to login and return 403 for other roles."""
    def decorator(view):
        @login_required
        @wraps(view)
        def protected_view(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return protected_view

    return decorator
