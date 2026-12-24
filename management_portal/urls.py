from django.urls import path
from . import views

app_name = 'management_portal'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('events/', views.events, name='events'),
    path('events/add/', views.event_create, name='event-add'),
    path('events/<int:event_id>/edit/', views.event_edit, name='event-edit'),
    path('attendance/', views.attendance, name='attendance'),
]
