from django.contrib import admin
from django.urls import path, include
from django.contrib.admin.views.decorators import staff_member_required
from django.conf import settings
from django.conf.urls.static import static
from website.views import admin_search, attendance_admin


urlpatterns = [
    path('admin/search/', staff_member_required(admin_search), name='admin-search'),
    path('admin/attendance/', staff_member_required(attendance_admin), name='admin-attendance'),
    path('admin/', admin.site.urls),
    path('manage/', include('management_portal.urls')),
    path('', include('website.urls')),
    
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
