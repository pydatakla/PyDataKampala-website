from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('about/', views.content_page, {'page_slug': 'about'}, name='about'),
    path('community/', views.content_page, {'page_slug': 'community'}, name='community'),
    path('events/', views.events, name='events'),
    path('events/<slug:slug>/', views.event_detail, name='event-detail'),
    path('resources/', views.content_page, {'page_slug': 'resources'}, name='resources'),
    path('join/', views.content_page, {'page_slug': 'join'}, name='join'),
    path('r-community/', views.r_community, name='r-community'),
    path('meetups/', views.content_page, {'page_slug': 'meetups'}, name='meetups'),
    path('open-source/', views.content_page, {'page_slug': 'open-source'}, name='open-source'),
]
