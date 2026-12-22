from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('about/', views.content_page, {'page_slug': 'about'}, name='about'),
    path('community/', views.content_page, {'page_slug': 'community'}, name='community'),
    path('events/', views.content_page, {'page_slug': 'events'}, name='events'),
    path('resources/', views.content_page, {'page_slug': 'resources'}, name='resources'),
    path('join/', views.content_page, {'page_slug': 'join'}, name='join'),
]
