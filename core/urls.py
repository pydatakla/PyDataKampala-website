from django.contrib import admin
from django.urls import path, include
from django.contrib.admin.views.decorators import staff_member_required
from website.views import admin_search


urlpatterns = [
    path('admin/search/', staff_member_required(admin_search), name='admin-search'),
    path('admin/', admin.site.urls),
    path('', include('website.urls')),
    
]
