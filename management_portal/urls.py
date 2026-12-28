from django.urls import path
from . import views

app_name = 'management_portal'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('events/', views.events, name='events'),
    path('events/add/', views.event_create, name='event-add'),
    path('events/<int:event_id>/edit/', views.event_edit, name='event-edit'),
    path('events/<int:event_id>/attendance/', views.attendance, name='event-attendance'),
    path('events/<int:event_id>/tickets/', views.event_tickets, name='event-tickets'),
    path('sponsors/', views.sponsors, name='sponsors'),
    path('sponsors/add/', views.sponsor_form, name='sponsor-add'),
    path('sponsors/<int:sponsor_id>/edit/', views.sponsor_form, name='sponsor-edit'),
    path('attendance/', views.attendance, name='attendance'),
    path('proposals/', views.proposal_reviews, name='proposal-reviews'),
    path('proposals/<int:proposal_id>/', views.proposal_review_detail, name='proposal-review-detail'),
    path('volunteers/', views.volunteers, name='volunteers'),
    path('volunteers/<int:volunteer_id>/onboard/', views.volunteer_onboarding, name='volunteer-onboarding'),
    path('first-login-password/', views.first_login_password, name='first-login-password'),
    path('settings/email/', views.email_settings, name='email-settings'),
    path('settings/email/connect/', views.gmail_connect, name='gmail-connect'),
    path('settings/email/callback/', views.gmail_callback, name='gmail-callback'),
    path('settings/meetup/connect/', views.meetup_connect, name='meetup-connect'),
    path('settings/meetup/callback/', views.meetup_callback, name='meetup-callback'),
    path('website-builder/', views.website_builder, name='website-builder'),
    path('website-builder/pages/add/', views.page_builder, name='page-builder-add'),
    path('website-builder/pages/<int:page_id>/edit/', views.page_builder, name='page-builder-edit'),
    path('website-builder/pages/<int:page_id>/preview/', views.page_preview, name='page-builder-preview'),
    path('website-builder/forms/add/', views.form_builder, name='form-builder-add'),
    path('website-builder/forms/<int:form_id>/edit/', views.form_builder, name='form-builder-edit'),
    path('website-builder/forms/<int:form_id>/preview/', views.form_preview, name='form-preview'),
    path('website-builder/forms/<int:form_id>/submissions/', views.form_submissions, name='form-submissions'),
    path(
        'website-builder/forms/<int:form_id>/submissions/<int:submission_id>/',
        views.form_submission_detail,
        name='form-submission-detail',
    ),
]
