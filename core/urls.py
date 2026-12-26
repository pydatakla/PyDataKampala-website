from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from management_portal.roles import (
    COMMUNITY_VOLUNTEER_ROLE,
    EVENTS_MANAGER_ROLE,
    portal_roles_required,
)
from website.views import admin_search, attendance_admin


urlpatterns = [
    path(
        'admin/search/',
        portal_roles_required(EVENTS_MANAGER_ROLE, COMMUNITY_VOLUNTEER_ROLE)(admin_search),
        name='admin-search',
    ),
    path(
        'admin/attendance/',
        portal_roles_required(EVENTS_MANAGER_ROLE)(attendance_admin),
        name='admin-attendance',
    ),
    path('admin/', admin.site.urls),
    path(
        'accounts/reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='registration/password_reset_confirm.html',
        ),
        name='password_reset_confirm',
    ),
    path(
        'accounts/reset/complete/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='registration/password_reset_complete.html',
        ),
        name='password_reset_complete',
    ),
    path('manage/', include('management_portal.urls')),
    path('', include('website.urls')),
    
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
