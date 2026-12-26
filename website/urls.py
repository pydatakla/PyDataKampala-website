from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('pages/<slug:slug>/', views.website_page, name='website-page'),
    path('about/', views.content_page, {'page_slug': 'about'}, name='about'),
    path('community/', views.content_page, {'page_slug': 'community'}, name='community'),
    path('events/', views.events, name='events'),
    path('events/<slug:slug>/', views.event_detail, name='event-detail'),
    path('events/<slug:slug>/cart/add/', views.add_ticket_to_cart, name='add-ticket-to-cart'),
    path('events/<slug:slug>/cart/remove/', views.remove_ticket_from_cart, name='remove-ticket-from-cart'),
    path('events/<slug:slug>/checkout/', views.ticket_checkout, name='ticket-checkout'),
    path('call-for-proposals/', views.call_for_proposals, name='call-for-proposals'),
    path('call-for-proposals/submit/', views.submit_proposal, name='submit-proposal'),
    path('volunteer/', views.volunteer, name='volunteer'),
    path('resources/', views.content_page, {'page_slug': 'resources'}, name='resources'),
    path('join/', views.content_page, {'page_slug': 'join'}, name='join'),
    path('r-community/', views.r_community, name='r-community'),
    path('meetups/', views.content_page, {'page_slug': 'meetups'}, name='meetups'),
    path('open-source/', views.content_page, {'page_slug': 'open-source'}, name='open-source'),
    path('forms/<slug:slug>/', views.website_form, name='website-form'),
]
