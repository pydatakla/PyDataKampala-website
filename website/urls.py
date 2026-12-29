from django.urls import path
from django.views.generic import RedirectView
from . import views

urlpatterns = [
    path(
        'favicon.ico',
        RedirectView.as_view(url='/static/images/pydata.png', permanent=True),
        name='favicon',
    ),
    path('', views.home, name='home'),
    path('pages/<slug:slug>/', views.website_page, name='website-page'),
    path('about/', views.content_page, {'page_slug': 'about'}, name='about'),
    path('community/', views.content_page, {'page_slug': 'community'}, name='community'),
    path('sponsors/', views.sponsor_page, name='sponsors'),
    path('events/', views.events, name='events'),
    path('events/<slug:slug>/recap/', views.event_recap, name='event-recap'),
    path('events/<slug:slug>/', views.event_detail, name='event-detail'),
    path('events/<slug:slug>/cart/add/', views.add_ticket_to_cart, name='add-ticket-to-cart'),
    path('events/<slug:slug>/cart/remove/', views.remove_ticket_from_cart, name='remove-ticket-from-cart'),
    path('events/<slug:slug>/checkout/', views.ticket_checkout, name='ticket-checkout'),
    path('call-for-proposals/', views.call_for_proposals, name='call-for-proposals'),
    path('call-for-proposals/submit/', views.submit_proposal, name='submit-proposal'),
    path('volunteer/', views.volunteer, name='volunteer'),
    path('resources/', views.pydata_resources, name='resources'),
    path('join/', views.content_page, {'page_slug': 'join'}, name='join'),
    path('r-community/', views.r_community, name='r-community'),
    path('meetups/', views.content_page, {'page_slug': 'meetups'}, name='meetups'),
    path('open-source/', views.content_page, {'page_slug': 'open-source'}, name='open-source'),
    path('forms/<slug:slug>/', views.website_form, name='website-form'),
]
