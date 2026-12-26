from django.conf import settings
from django.contrib.auth import update_session_auth_hash
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.deprecation import MiddlewareMixin

from .models import PortalAccessProfile


class ForcePortalPasswordChangeMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        if not request.user.is_authenticated:
            return None
        if request.path_info.startswith((settings.STATIC_URL, settings.MEDIA_URL)):
            return None

        logout_path = reverse('admin:logout')
        password_change_path = reverse('management_portal:first-login-password')
        if request.path_info == logout_path:
            return None
        if not request.path_info.startswith(('/admin/', '/manage/')) and request.path_info != password_change_path:
            return None

        try:
            access_profile = request.user.portal_access_profile
        except PortalAccessProfile.DoesNotExist:
            return None
        if not access_profile.must_change_password:
            return None

        if not access_profile.temporary_password_used:
            request.user.set_unusable_password()
            request.user.save(update_fields=('password',))
            access_profile.temporary_password_used = True
            access_profile.save(update_fields=('temporary_password_used',))
            update_session_auth_hash(request, request.user)

        if request.path_info != password_change_path:
            return redirect(password_change_path)
        return None
