from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse


EVENTS_MANAGER_ROLE = 'Events Manager'
COMMUNITY_VOLUNTEER_ROLE = 'Community Volunteer'


def user_has_any_portal_role(user, *roles):
    if not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return True
    if not user.is_staff or not roles:
        return False
    return user.groups.filter(name__in=roles).exists()


def portal_roles_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path(), reverse('admin:login'))
            if user_has_any_portal_role(user, *roles):
                return view(request, *args, **kwargs)
            raise PermissionDenied

        return wrapped

    return decorator
