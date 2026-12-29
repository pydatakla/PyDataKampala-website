import csv
import json
import base64
import hashlib
import logging
import secrets
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.models import Group
from django.db import transaction
from django.core.paginator import Paginator
from django.core.mail import EmailMessage
from django.core.exceptions import ImproperlyConfigured
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from website.models import (
    Attendance,
    Event,
    EventGalleryImage,
    FormSubmission,
    GmailAccountConnection,
    GmailOAuthClientConfiguration,
    MeetupAccountConnection,
    TicketPackage,
    Page,
    PageSection,
    ProposalSubmission,
    RSVP,
    SiteConfiguration,
    Sponsor,
    VolunteerSubmission,
    WebsiteForm,
    WebsiteFormField,
)
from website.google_drive import DriveFolderImportError, download_public_drive_folder_images
from .forms import EventManagementForm, PostEventRecapForm, SiteConfigurationForm, SponsorManagementForm, VolunteerOnboardingForm
from .models import PortalAccessProfile
from .roles import (
    COMMUNITY_VOLUNTEER_ROLE,
    EVENTS_MANAGER_ROLE,
    portal_roles_required,
    user_has_any_portal_role,
)


logger = logging.getLogger(__name__)
from website.email_backend import (
    encrypt_refresh_token,
    encrypt_secret,
    exchange_authorization_code,
    get_google_email,
    get_oauth_client_credentials,
)
from website.meetup import (
    MeetupAPIError,
    build_authorization_url,
    exchange_authorization_code as exchange_meetup_authorization_code,
)

PAGE_ACTION_ROUTE_CHOICES = (
    ('home', 'Home'),
    ('about', 'About'),
    ('community', 'Community'),
    ('events', 'Events'),
    ('call-for-proposals', 'Call for proposals'),
    ('volunteer', 'Volunteer'),
    ('resources', 'Resources'),
    ('join', 'Join'),
    ('r-community', 'R community'),
    ('meetups', 'Meetups'),
    ('open-source', 'Open source'),
)


def validate_ticket_packages(post_data):
    errors = []
    prices = post_data.getlist('package_price')
    quantities = post_data.getlist('package_quantity')
    currencies = post_data.getlist('package_currency')

    for index, price in enumerate(prices):
        try:
            amount = Decimal(price.strip() or '0')
            if not amount.is_finite() or amount < 0:
                raise InvalidOperation
        except InvalidOperation:
            errors.append(f'Ticket package {index + 1} needs a valid non-negative price.')

    for index, quantity in enumerate(quantities):
        if quantity.strip():
            try:
                if int(quantity) < 1:
                    raise ValueError
            except ValueError:
                errors.append(f'Ticket package {index + 1} needs a positive whole-number quantity.')

    for index, currency in enumerate(currencies):
        if len(currency.strip()) > 10:
            errors.append(f'Ticket package {index + 1} currency must be 10 characters or fewer.')

    return errors


def save_ticket_packages(event, post_data):
    package_ids = post_data.getlist('package_id')
    names = post_data.getlist('package_name')
    descriptions = post_data.getlist('package_description')
    prices = post_data.getlist('package_price')
    currencies = post_data.getlist('package_currency')
    quantities = post_data.getlist('package_quantity')
    active_values = post_data.getlist('package_active')

    retained_ids = []
    for index, name in enumerate(names):
        name = name.strip()
        if not name:
            continue
        price = prices[index].strip() if index < len(prices) else ''
        currency = currencies[index].strip().upper() if index < len(currencies) else 'UGX'
        quantity = quantities[index].strip() if index < len(quantities) else ''
        package = None
        if index < len(package_ids) and package_ids[index]:
            package = event.ticket_packages.filter(pk=package_ids[index]).first()
        if package is None:
            package = TicketPackage(event=event)
        package.name = name
        package.description = descriptions[index].strip() if index < len(descriptions) else ''
        package.price = price or 0
        package.currency = currency or 'UGX'
        package.quantity_available = int(quantity) if quantity else None
        package.is_active = str(index) in active_values
        package.position = index
        package.save()
        retained_ids.append(package.pk)
    event.ticket_packages.exclude(pk__in=retained_ids).update(is_active=False)


def save_event_gallery(event, form, post_data, imported_uploads=()):
    remove_ids = post_data.getlist('remove_gallery_images')
    for image in event.gallery_images.filter(pk__in=remove_ids):
        image.image.delete(save=False)
        image.delete()

    last_image = event.gallery_images.order_by('-display_order').first()
    next_order = last_image.display_order + 1 if last_image else 0
    uploads = list(form.cleaned_data.get('gallery_images', [])) + list(imported_uploads)
    for offset, upload in enumerate(uploads):
        EventGalleryImage.objects.create(
            event=event,
            image=upload,
            display_order=next_order + offset,
        )


def superuser_required(view):
    return user_passes_test(
        lambda user: user.is_authenticated and user.is_active and user.is_superuser,
        login_url='admin:login',
    )(view)


@portal_roles_required(EVENTS_MANAGER_ROLE, COMMUNITY_VOLUNTEER_ROLE)
def dashboard(request):
    today = timezone.localdate()
    sort = request.GET.get('sort', 'start_date')
    sort_map = {
        'title': 'title',
        'start_date': 'start_date',
        'location': 'location',
        'rsvps': 'rsvp_count',
    }
    sort_field = sort_map.get(sort, 'start_date')
    if sort.startswith('-'):
        sort_field = sort_map.get(sort.lstrip('-'), 'start_date')
        sort_field = f'-{sort_field}'
    upcoming_events = Event.objects.filter(
        is_published=True,
    ).filter(
        Q(end_date__gte=today) | Q(end_date__isnull=True, start_date__gte=today)
    ).annotate(rsvp_count=Count('rsvps'))
    upcoming_events = upcoming_events.order_by(sort_field, 'title')
    page_size = request.GET.get('page_size', '10')
    if page_size not in ('10', '25', '50', '100'):
        page_size = '10'
    upcoming_page = Paginator(upcoming_events, int(page_size)).get_page(request.GET.get('page', 1))
    can_manage_events = user_has_any_portal_role(request.user, EVENTS_MANAGER_ROLE)
    return render(request, 'management/dashboard.html', {
        'event_count': Event.objects.count(),
        'upcoming_count': Event.objects.filter(is_published=True).filter(
            Q(end_date__gte=today) | Q(end_date__isnull=True, start_date__gte=today)
        ).count(),
        'rsvp_count': RSVP.objects.count(),
        'attended_count': Attendance.objects.filter(status=Attendance.STATUS_ATTENDED).count(),
        'pending_proposal_count': ProposalSubmission.objects.filter(status__in=(
            ProposalSubmission.STATUS_SUBMITTED,
            ProposalSubmission.STATUS_UNDER_REVIEW,
        )).count(),
        'volunteer_count': VolunteerSubmission.objects.count(),
        'upcoming_events': upcoming_page,
        'sort': sort,
        'page_size': page_size,
        'can_manage_events': can_manage_events,
        'can_manage_volunteers': user_has_any_portal_role(request.user, COMMUNITY_VOLUNTEER_ROLE),
    })


@portal_roles_required(EVENTS_MANAGER_ROLE, COMMUNITY_VOLUNTEER_ROLE)
def events(request):
    query = request.GET.get('q', '').strip()
    sort = request.GET.get('sort', '-start_date')
    sort_map = {
        'title': 'title',
        '-title': '-title',
        'start_date': 'start_date',
        '-start_date': '-start_date',
        'location': 'location',
        '-location': '-location',
    }
    can_manage_events = user_has_any_portal_role(request.user, EVENTS_MANAGER_ROLE)
    event_list = Event.objects.all() if can_manage_events else Event.objects.filter(is_published=True)
    if query:
        event_list = event_list.filter(
            Q(title__icontains=query)
            | Q(location__icontains=query)
            | Q(category__icontains=query)
        )
    event_list = event_list.annotate(rsvp_count=Count('rsvps')).order_by(
        sort_map.get(sort, '-start_date'),
        'title',
    )
    page_size = request.GET.get('page_size', '25')
    if page_size not in ('10', '25', '50', '100'):
        page_size = '25'
    page = Paginator(event_list, int(page_size)).get_page(request.GET.get('page', 1))
    return render(request, 'management/events.html', {
        'page': page,
        'query': query,
        'sort': sort,
        'page_size': page_size,
        'can_manage_events': can_manage_events,
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
def post_events(request):
    today = timezone.localdate()
    event_list = Event.objects.filter(
        Q(end_date__lt=today) | Q(end_date__isnull=True, start_date__lt=today)
    ).prefetch_related('gallery_images').order_by('-end_date', '-start_date', 'title')
    page = Paginator(event_list, 25).get_page(request.GET.get('page', 1))
    return render(request, 'management/post_events.html', {
        'page': page,
        'can_manage_events': True,
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
def post_event_recap(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    form = PostEventRecapForm(request.POST or None, request.FILES or None, instance=event)
    if request.method == 'POST' and form.is_valid():
        try:
            imported_uploads = (
                download_public_drive_folder_images(form.cleaned_data['drive_folder_url'])
                if form.cleaned_data['drive_folder_url']
                else []
            )
        except DriveFolderImportError as error:
            form.add_error('drive_folder_url', str(error))
            return render(request, 'management/post_event_recap.html', {
                'form': form,
                'event': event,
                'can_manage_events': True,
            })
        event = form.save()
        save_event_gallery(event, form, request.POST, imported_uploads)
        messages.success(request, 'Post-event recap updated successfully.')
        return redirect('management_portal:post-events')
    return render(request, 'management/post_event_recap.html', {
        'form': form,
        'event': event,
        'can_manage_events': True,
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
def event_create(request):
    initial = {'call_for_proposals': True} if request.GET.get('call_for_proposals') == '1' else None
    form = EventManagementForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        errors = validate_ticket_packages(request.POST)
        if errors:
            for error in errors:
                messages.error(request, error)
            return render(request, 'management/event_form.html', {
                'form': form,
                'mode': 'Create',
                'ticket_packages': [],
            })
        event = form.save()
        save_ticket_packages(event, request.POST)
        messages.success(request, 'Event created successfully.')
        return redirect('management_portal:events')
    return render(request, 'management/event_form.html', {
        'form': form,
        'mode': 'Create',
        'ticket_packages': [],
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
def event_edit(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    form = EventManagementForm(request.POST or None, request.FILES or None, instance=event)
    if request.method == 'POST' and form.is_valid():
        errors = validate_ticket_packages(request.POST)
        if errors:
            for error in errors:
                messages.error(request, error)
            return render(request, 'management/event_form.html', {
                'form': form,
                'mode': 'Edit',
                'event': event,
                'ticket_packages': event.ticket_packages.order_by('position', 'id'),
            })
        event = form.save()
        save_ticket_packages(event, request.POST)
        messages.success(request, 'Event updated successfully.')
        return redirect('management_portal:events')
    return render(request, 'management/event_form.html', {
        'form': form,
        'mode': 'Edit',
        'event': event,
        'ticket_packages': event.ticket_packages.order_by('position', 'id'),
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
@require_http_methods(['GET', 'POST'])
def event_delete(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    if request.method == 'POST':
        for gallery_image in event.gallery_images.all():
            gallery_image.image.delete(save=False)
        if event.poster:
            event.poster.delete(save=False)
        if event.speaker_photo:
            event.speaker_photo.delete(save=False)
        event.delete()
        messages.success(request, 'Event deleted successfully.')
        return redirect('management_portal:events')
    return render(request, 'management/event_delete.html', {
        'event': event,
        'can_manage_events': True,
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
def sponsors(request):
    sponsor_list = Sponsor.objects.all()
    query = request.GET.get('q', '').strip()
    if query:
        sponsor_list = sponsor_list.filter(name__icontains=query)
    return render(request, 'management/sponsors.html', {
        'sponsors': sponsor_list,
        'query': query,
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
def sponsor_form(request, sponsor_id=None):
    sponsor = get_object_or_404(Sponsor, pk=sponsor_id) if sponsor_id else None
    form = SponsorManagementForm(
        request.POST or None,
        request.FILES or None,
        instance=sponsor,
    )
    mode = 'Edit' if sponsor else 'Add'
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Sponsor {mode.lower()}ed successfully.')
        return redirect('management_portal:sponsors')
    return render(request, 'management/sponsor_form.html', {
        'form': form,
        'mode': mode,
        'sponsor': sponsor,
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
def attendance(request, event_id=None):
    requested_event_id = event_id if event_id is not None else request.GET.get('event')
    if event_id is not None:
        get_object_or_404(Event, pk=event_id)
    event_id = str(requested_event_id) if requested_event_id is not None else None
    query = request.GET.get('q', '').strip()
    sort = request.GET.get('sort', 'full_name')
    sort_map = {
        'full_name': 'full_name',
        '-full_name': '-full_name',
        'email': 'email',
        '-email': '-email',
        'event': 'event__title',
        '-event': '-event__title',
        'status': 'status',
        '-status': '-status',
    }
    rsvp_status = request.GET.get('rsvp_status')
    attendance_status = request.GET.get('attendance_status')

    registrations = RSVP.objects.select_related('event', 'attendance').order_by('event__start_date', 'full_name')
    if event_id:
        registrations = registrations.filter(event_id=event_id)
    if rsvp_status:
        registrations = registrations.filter(status=rsvp_status)
    if attendance_status:
        if attendance_status == Attendance.STATUS_NOT_CHECKED_IN:
            registrations = registrations.filter(Q(attendance__status=attendance_status) | Q(attendance__isnull=True))
        else:
            registrations = registrations.filter(attendance__status=attendance_status)
    if query:
        registrations = registrations.filter(
            Q(full_name__icontains=query)
            | Q(email__icontains=query)
            | Q(event__title__icontains=query)
            | Q(organization__icontains=query)
        )

    if request.method == 'POST':
        action = request.POST.get('action')
        rsvp_ids = request.POST.getlist('rsvp_ids')
        if action in ('check_in', 'attended', 'absent'):
            status = (
                Attendance.STATUS_ATTENDED
                if action in ('check_in', 'attended')
                else Attendance.STATUS_ABSENT
            )
            updated = 0
            rsvp_queryset = RSVP.objects.filter(pk__in=rsvp_ids).select_related('event')
            if event_id:
                rsvp_queryset = rsvp_queryset.filter(event_id=event_id)
            for rsvp in rsvp_queryset:
                Attendance.objects.update_or_create(
                    rsvp=rsvp,
                    defaults={
                        'event': rsvp.event,
                        'status': status,
                        'checked_in_at': timezone.now() if status == Attendance.STATUS_ATTENDED else None,
                        'recorded_by': request.user,
                    },
                )
                updated += 1
            messages.success(request, f'{updated} attendance record{"s" if updated != 1 else ""} updated.')
            return redirect(request.get_full_path())

    if request.GET.get('export') == 'csv':
        return export_attendance_csv(registrations)

    selected_event = Event.objects.filter(pk=event_id).first() if event_id else None
    scoped_rsvps = RSVP.objects.filter(event=selected_event) if selected_event else RSVP.objects.all()
    attended = Attendance.objects.filter(
        rsvp__in=scoped_rsvps,
        status=Attendance.STATUS_ATTENDED,
    ).count()
    absent = Attendance.objects.filter(
        rsvp__in=scoped_rsvps,
        status=Attendance.STATUS_ABSENT,
    ).count()
    total = scoped_rsvps.count()

    registrations = registrations.order_by(sort_map.get(sort, 'full_name'), 'full_name')
    page_size = request.GET.get('page_size', '25')
    if page_size not in ('10', '25', '50', '100'):
        page_size = '25'
    page = Paginator(registrations, int(page_size)).get_page(request.GET.get('page', 1))
    return render(request, 'management/attendance.html', {
        'page': page,
        'events': Event.objects.order_by('-start_date', 'title'),
        'query': query,
        'selected_event_id': event_id,
        'selected_rsvp_status': rsvp_status,
        'selected_attendance_status': attendance_status,
        'total_registered': total,
        'total_attended': attended,
        'total_absent': absent,
        'attendance_rate': round(attended / total * 100, 1) if total else 0,
        'sort': sort,
        'page_size': page_size,
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
def event_tickets(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    query = request.GET.get('q', '').strip()
    if event.ticket_type == Event.TICKET_TYPE_PAID:
        attendees = RSVP.objects.none()
    else:
        attendees = RSVP.objects.filter(
            event=event,
            status='registered',
        ).select_related('ticket_package').order_by('ticket_package__name', 'full_name')
        if query:
            attendees = attendees.filter(
                Q(full_name__icontains=query) | Q(email__icontains=query)
        )
    return render(request, 'management/event_tickets.html', {
        'event': event,
        'attendees': attendees,
        'query': query,
        'is_paid': event.ticket_type == Event.TICKET_TYPE_PAID,
    })


@superuser_required
def email_settings(request):
    connection = GmailAccountConnection.objects.filter(pk=1).first()
    site_configuration = SiteConfiguration.objects.filter(pk=1).first()
    site_configuration_form = SiteConfigurationForm(
        instance=site_configuration or SiteConfiguration(pk=1),
    )
    redirect_uri = request.build_absolute_uri(reverse('management_portal:gmail-callback'))
    meetup_connection = MeetupAccountConnection.objects.filter(pk=1).first()
    meetup_redirect_uri = request.build_absolute_uri(reverse('management_portal:meetup-callback'))
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save_site_configuration':
            old_logo_name = (
                site_configuration.logo.name
                if site_configuration and site_configuration.logo else ''
            )
            site_configuration_form = SiteConfigurationForm(
                request.POST,
                request.FILES,
                instance=site_configuration or SiteConfiguration(pk=1),
            )
            if site_configuration_form.is_valid():
                site_configuration = site_configuration_form.save()
                if old_logo_name and old_logo_name != site_configuration.logo.name:
                    site_configuration.logo.storage.delete(old_logo_name)
                messages.success(request, 'Website contact and branding settings saved.')
                return redirect('management_portal:email-settings')
        if action == 'disconnect':
            GmailAccountConnection.objects.filter(pk=1).delete()
            messages.success(request, 'Gmail has been disconnected.')
            return redirect('management_portal:email-settings')
        if action == 'disconnect_meetup':
            MeetupAccountConnection.objects.filter(pk=1).delete()
            messages.success(request, 'Meetup has been disconnected.')
            return redirect('management_portal:email-settings')
        if action == 'upload_oauth_client':
            uploaded_file = request.FILES.get('oauth_client_file')
            if uploaded_file is None:
                messages.error(request, 'Choose the Google OAuth Web client JSON file to upload.')
            elif uploaded_file.size > 64 * 1024:
                messages.error(request, 'The OAuth client file is too large. Choose the JSON file downloaded from Google Cloud.')
            else:
                try:
                    document = json.loads(uploaded_file.read(64 * 1024 + 1).decode('utf-8-sig'))
                    web_client = document.get('web') if isinstance(document, dict) else None
                    if not isinstance(web_client, dict):
                        raise ValueError('This is not a Google OAuth Web application client file.')
                    client_id = web_client.get('client_id')
                    client_secret = web_client.get('client_secret')
                    redirect_uris = web_client.get('redirect_uris', [])
                    if not isinstance(client_id, str) or not client_id.strip() or not isinstance(client_secret, str) or not client_secret.strip():
                        raise ValueError('The JSON file is missing the OAuth client ID or secret.')
                    if not isinstance(redirect_uris, list) or redirect_uri not in redirect_uris:
                        raise ValueError('Add the callback URI shown below to this OAuth client in Google Cloud, then download the JSON file again.')

                    GmailOAuthClientConfiguration.objects.update_or_create(
                        pk=1,
                        defaults={
                            'encrypted_credentials': encrypt_secret(json.dumps({
                                'client_id': client_id,
                                'client_secret': client_secret,
                            })),
                            'configured_by': request.user,
                        },
                    )
                    messages.success(request, 'Google OAuth client file uploaded and encrypted. You can now connect Gmail.')
                except (ImproperlyConfigured, UnicodeDecodeError, ValueError) as error:
                    messages.error(request, str(error))
            return redirect('management_portal:email-settings')
        if action == 'send_test':
            if connection is None:
                messages.error(request, 'Connect Gmail before sending a test email.')
            else:
                try:
                    test_message = EmailMessage(
                        'PyData Kampala email connection test',
                        'Your portal is connected to Gmail and can send email.',
                        None,
                        [connection.email],
                    )
                    test_message.send(fail_silently=False)
                    messages.success(request, f'Test email sent to {connection.email}.')
                except (ImproperlyConfigured, RuntimeError):
                    logger.exception('Could not send Gmail connection test email.')
                    messages.error(request, 'The test email could not be sent. Check the portal logs and Gmail connection.')
            return redirect('management_portal:email-settings')

    oauth_configuration_error = ''
    try:
        oauth_client_configured = get_oauth_client_credentials() is not None
    except ImproperlyConfigured as error:
        oauth_client_configured = False
        oauth_configuration_error = str(error)
    token_encryption_configured = bool(settings.GMAIL_TOKEN_ENCRYPTION_KEY)
    meetup_oauth_configured = bool(settings.MEETUP_OAUTH_CLIENT_ID and settings.MEETUP_OAUTH_CLIENT_SECRET)
    return render(request, 'management/email_settings.html', {
        'connection': connection,
        'site_configuration': site_configuration_form.instance,
        'site_configuration_form': site_configuration_form,
        'oauth_ready': oauth_client_configured and token_encryption_configured,
        'oauth_client_configured': oauth_client_configured,
        'oauth_configuration_error': oauth_configuration_error,
        'token_encryption_configured': token_encryption_configured,
        'redirect_uri': redirect_uri,
        'meetup_connection': meetup_connection,
        'meetup_oauth_configured': meetup_oauth_configured,
        'meetup_token_encryption_configured': token_encryption_configured,
        'meetup_redirect_uri': meetup_redirect_uri,
    })


@superuser_required
def gmail_connect(request):
    try:
        oauth_credentials = get_oauth_client_credentials()
    except ImproperlyConfigured as error:
        messages.error(request, str(error))
        return redirect('management_portal:email-settings')
    if oauth_credentials is None or not settings.GMAIL_TOKEN_ENCRYPTION_KEY:
        messages.error(request, 'Upload the Google OAuth Web client JSON and configure the token encryption key before connecting Gmail.')
        return redirect('management_portal:email-settings')

    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode('ascii')).digest()
    ).decode('ascii').rstrip('=')
    request.session['gmail_oauth_state'] = state
    request.session['gmail_oauth_verifier'] = verifier
    request.session['gmail_oauth_started'] = timezone.now().timestamp()
    redirect_uri = request.build_absolute_uri(reverse('management_portal:gmail-callback'))
    authorization_url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode({
        'client_id': oauth_credentials[0],
        'redirect_uri': redirect_uri,
        'response_type': 'code',
        'scope': 'openid email https://www.googleapis.com/auth/gmail.send',
        'access_type': 'offline',
        'prompt': 'consent',
        'include_granted_scopes': 'true',
        'state': state,
        'code_challenge': challenge,
        'code_challenge_method': 'S256',
    })
    return redirect(authorization_url)


@superuser_required
def gmail_callback(request):
    saved_state = request.session.pop('gmail_oauth_state', '')
    verifier = request.session.pop('gmail_oauth_verifier', '')
    started_at = request.session.pop('gmail_oauth_started', 0)
    received_state = request.GET.get('state', '')
    if not saved_state or not secrets.compare_digest(saved_state, received_state):
        messages.error(request, 'Gmail authorization could not be verified. Please try connecting again.')
        return redirect('management_portal:email-settings')
    if timezone.now().timestamp() - started_at > 600:
        messages.error(request, 'Gmail authorization expired. Please try connecting again.')
        return redirect('management_portal:email-settings')
    if request.GET.get('error'):
        messages.error(request, 'Gmail access was not approved.')
        return redirect('management_portal:email-settings')

    try:
        token_data = exchange_authorization_code(
            request.GET.get('code', ''),
            request.build_absolute_uri(reverse('management_portal:gmail-callback')),
            verifier,
        )
        email = get_google_email(token_data['access_token'])
        refresh_token = token_data.get('refresh_token')
        existing = GmailAccountConnection.objects.filter(pk=1).first()
        if not refresh_token and existing and existing.email.lower() == email.lower():
            encrypted_refresh_token = existing.encrypted_refresh_token
        elif refresh_token:
            encrypted_refresh_token = encrypt_refresh_token(refresh_token)
        else:
            raise RuntimeError('Google did not provide an offline refresh token. Revoke portal access in Google and reconnect.')

        GmailAccountConnection.objects.update_or_create(
            pk=1,
            defaults={
                'email': email,
                'encrypted_refresh_token': encrypted_refresh_token,
                'connected_by': request.user,
            },
        )
    except (ImproperlyConfigured, KeyError, RuntimeError, ValueError):
        logger.exception('Gmail account connection failed.')
        messages.error(request, 'Gmail could not be connected. Check OAuth settings and portal logs, then try again.')
        return redirect('management_portal:email-settings')

    messages.success(request, f'Gmail account {email} connected successfully.')
    return redirect('management_portal:email-settings')


@superuser_required
def meetup_connect(request):
    state = secrets.token_urlsafe(32)
    request.session['meetup_oauth_state'] = state
    request.session['meetup_oauth_started'] = timezone.now().timestamp()
    redirect_uri = request.build_absolute_uri(reverse('management_portal:meetup-callback'))
    try:
        authorization_url = build_authorization_url(redirect_uri, state)
    except MeetupAPIError as error:
        request.session.pop('meetup_oauth_state', None)
        request.session.pop('meetup_oauth_started', None)
        messages.error(request, str(error))
        return redirect('management_portal:email-settings')
    if not settings.GMAIL_TOKEN_ENCRYPTION_KEY:
        request.session.pop('meetup_oauth_state', None)
        request.session.pop('meetup_oauth_started', None)
        messages.error(request, 'Configure GMAIL_TOKEN_ENCRYPTION_KEY before linking Meetup.')
        return redirect('management_portal:email-settings')
    return redirect(authorization_url)


@superuser_required
def meetup_callback(request):
    saved_state = request.session.pop('meetup_oauth_state', '')
    started_at = request.session.pop('meetup_oauth_started', 0)
    received_state = request.GET.get('state', '')
    if not saved_state or not secrets.compare_digest(saved_state, received_state):
        messages.error(request, 'Meetup authorization could not be verified. Please try connecting again.')
        return redirect('management_portal:email-settings')
    if timezone.now().timestamp() - started_at > 600:
        messages.error(request, 'Meetup authorization expired. Please try connecting again.')
        return redirect('management_portal:email-settings')
    if request.GET.get('error'):
        messages.error(request, 'Meetup access was not approved.')
        return redirect('management_portal:email-settings')

    try:
        token_data = exchange_meetup_authorization_code(
            request.GET.get('code', ''),
            request.build_absolute_uri(reverse('management_portal:meetup-callback')),
        )
        MeetupAccountConnection.objects.update_or_create(
            pk=1,
            defaults={
                'encrypted_token_data': encrypt_secret(json.dumps(token_data)),
                'connected_by': request.user,
            },
        )
    except (ImproperlyConfigured, MeetupAPIError, TypeError, ValueError):
        logger.exception('Meetup account connection failed.')
        messages.error(request, 'Meetup could not be connected. Check OAuth settings and portal logs, then try again.')
        return redirect('management_portal:email-settings')

    messages.success(request, 'Meetup account connected successfully.')
    return redirect('management_portal:email-settings')


def export_attendance_csv(registrations):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="management-attendance.csv"'
    writer = csv.writer(response)
    writer.writerow(('Full Name', 'Email', 'Event', 'RSVP Status', 'Attendance Status', 'Check-in Time'))
    for rsvp in registrations:
        attendance = getattr(rsvp, 'attendance', None)
        writer.writerow((
            rsvp.full_name,
            rsvp.email,
            rsvp.event.title,
            rsvp.get_status_display(),
            attendance.get_status_display() if attendance else 'Not checked in',
            attendance.checked_in_at.isoformat() if attendance and attendance.checked_in_at else '',
        ))
    return response


@portal_roles_required(EVENTS_MANAGER_ROLE)
def proposal_reviews(request):
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    proposal_type = request.GET.get('type', '').strip()
    proposals = ProposalSubmission.objects.select_related('event', 'reviewed_by')

    if query:
        proposals = proposals.filter(
            Q(full_name__icontains=query)
            | Q(email__icontains=query)
            | Q(organization__icontains=query)
            | Q(proposal_title__icontains=query)
            | Q(abstract__icontains=query)
        )
    if status:
        proposals = proposals.filter(status=status)
    if proposal_type:
        proposals = proposals.filter(proposal_type=proposal_type)

    proposals = proposals.order_by('-created_at')
    page = Paginator(proposals, 25).get_page(request.GET.get('page', 1))
    return render(request, 'management/proposal_reviews.html', {
        'page': page,
        'query': query,
        'selected_status': status,
        'selected_type': proposal_type,
        'status_choices': ProposalSubmission.STATUS_CHOICES,
        'type_choices': ProposalSubmission.TYPE_CHOICES,
        'pending_count': ProposalSubmission.objects.filter(status__in=(
            ProposalSubmission.STATUS_SUBMITTED,
            ProposalSubmission.STATUS_UNDER_REVIEW,
        )).count(),
    })


@portal_roles_required(EVENTS_MANAGER_ROLE)
def proposal_review_detail(request, proposal_id):
    proposal = get_object_or_404(
        ProposalSubmission.objects.select_related('event', 'reviewed_by'),
        pk=proposal_id,
    )

    if request.method == 'POST':
        status = request.POST.get('status')
        valid_statuses = {value for value, _ in ProposalSubmission.STATUS_CHOICES}
        if status not in valid_statuses:
            messages.error(request, 'Please select a valid review status.')
        else:
            proposal.status = status
            proposal.reviewer_notes = request.POST.get('reviewer_notes', '').strip()
            event_id = request.POST.get('event')
            if event_id:
                proposal.event = get_object_or_404(Event, pk=event_id)
            else:
                proposal.event = None
            proposal.reviewed_by = request.user
            proposal.reviewed_at = timezone.now()
            proposal.save()
            messages.success(request, 'Proposal review updated.')
            return redirect('management_portal:proposal-reviews')

    return render(request, 'management/proposal_review_detail.html', {
        'proposal': proposal,
        'status_choices': ProposalSubmission.STATUS_CHOICES,
        'events': Event.objects.order_by('-start_date', 'title'),
    })


def _new_volunteer_username(email, user_model):
    base = slugify(email.partition('@')[0])[:120] or 'volunteer'
    username = base
    suffix = 1
    while user_model._default_manager.filter(username__iexact=username).exists():
        suffix += 1
        suffix_text = f'-{suffix}'
        username = f'{base[:150 - len(suffix_text)]}{suffix_text}'
    return username


@portal_roles_required(COMMUNITY_VOLUNTEER_ROLE)
def volunteers(request):
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    volunteer_list = VolunteerSubmission.objects.select_related('assigned_event', 'portal_user')

    if query:
        volunteer_list = volunteer_list.filter(
            Q(full_name__icontains=query)
            | Q(email__icontains=query)
            | Q(phone__icontains=query)
            | Q(organization__icontains=query)
            | Q(interests__icontains=query)
            | Q(skills__icontains=query)
        )
    if status:
        volunteer_list = volunteer_list.filter(status=status)

    if request.method == 'POST':
        selected_status = request.POST.get('status')
        valid_statuses = {value for value, _ in VolunteerSubmission.STATUS_CHOICES}
        volunteer_ids = request.POST.getlist('volunteer_ids')
        if selected_status == VolunteerSubmission.STATUS_ACCEPTED:
            messages.error(request, 'Use Accept and invite to accept an application and grant portal access.')
        elif selected_status in valid_statuses:
            VolunteerSubmission.objects.filter(pk__in=volunteer_ids).update(status=selected_status)
            messages.success(request, 'Volunteer status updated.')
        else:
            messages.error(request, 'Please select a valid volunteer status.')
        return redirect(request.get_full_path())

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="pydata-kampala-volunteers.csv"'
        writer = csv.writer(response)
        writer.writerow(('Name', 'Email', 'Phone', 'Organization', 'Interests', 'Skills', 'Availability', 'Assigned event', 'Message', 'Status', 'Submitted at'))
        for volunteer in volunteer_list:
            writer.writerow((
                volunteer.full_name,
                volunteer.email,
                volunteer.phone,
                volunteer.organization,
                volunteer.interests,
                volunteer.skills,
                volunteer.availability,
                volunteer.assigned_event.title if volunteer.assigned_event else '',
                volunteer.message,
                volunteer.get_status_display(),
                volunteer.created_at.isoformat(),
            ))
        return response

    volunteer_list = volunteer_list.order_by('-created_at')
    page = Paginator(volunteer_list, 25).get_page(request.GET.get('page', 1))
    return render(request, 'management/volunteers.html', {
        'page': page,
        'query': query,
        'selected_status': status,
        'status_choices': VolunteerSubmission.STATUS_CHOICES,
        'bulk_status_choices': tuple(
            (value, label)
            for value, label in VolunteerSubmission.STATUS_CHOICES
            if value != VolunteerSubmission.STATUS_ACCEPTED
        ),
    })


@portal_roles_required(COMMUNITY_VOLUNTEER_ROLE)
def volunteer_onboarding(request, volunteer_id):
    volunteer = get_object_or_404(
        VolunteerSubmission.objects.select_related('assigned_event', 'portal_user'),
        pk=volunteer_id,
    )
    role_names = (
        (COMMUNITY_VOLUNTEER_ROLE, EVENTS_MANAGER_ROLE)
        if request.user.is_superuser
        else (COMMUNITY_VOLUNTEER_ROLE,)
    )
    initial = {}
    if volunteer.assigned_event_id:
        initial['event'] = volunteer.assigned_event_id
    if volunteer.portal_user_id:
        current_role = volunteer.portal_user.groups.filter(name__in=role_names).first()
        if current_role:
            initial['role'] = current_role.pk
    if 'role' not in initial:
        default_role = Group.objects.filter(name=COMMUNITY_VOLUNTEER_ROLE).first()
        if default_role:
            initial['role'] = default_role.pk

    form = VolunteerOnboardingForm(
        request.POST or None,
        allowed_roles=role_names,
        initial=initial,
    )
    if request.method == 'POST' and form.is_valid():
        user_model = get_user_model()
        existing_accounts = user_model._default_manager.filter(
            email__iexact=volunteer.email,
        ).order_by('pk')

        if volunteer.portal_user_id:
            portal_user = volunteer.portal_user
            if portal_user.email.casefold() != volunteer.email.casefold():
                messages.error(request, 'The linked account email differs from this application. Update it in User Management before resending an invitation.')
                return redirect('management_portal:volunteer-onboarding', volunteer_id=volunteer.pk)
        elif existing_accounts.count() > 1:
            messages.error(request, 'More than one user has this email address. Resolve the duplicate accounts in User Management before inviting this applicant.')
            return redirect('management_portal:volunteers')
        else:
            portal_user = existing_accounts.first()

        if portal_user and not request.user.is_superuser:
            has_community_role = portal_user.groups.filter(name=COMMUNITY_VOLUNTEER_ROLE).exists()
            has_events_manager_role = portal_user.groups.filter(name=EVENTS_MANAGER_ROLE).exists()
            if (
                portal_user.is_superuser
                or not portal_user.is_active
                or has_events_manager_role
                or (portal_user.is_staff and not has_community_role)
            ):
                messages.error(request, 'Only a Site Admin can update access for an existing staff or inactive account.')
                return redirect('management_portal:volunteers')

        try:
            with transaction.atomic():
                temporary_password = secrets.token_urlsafe(16)
                if portal_user is None:
                    name_parts = volunteer.full_name.split(maxsplit=1)
                    portal_user = user_model._default_manager.create_user(
                        username=_new_volunteer_username(volunteer.email, user_model),
                        email=volunteer.email,
                        password=temporary_password,
                        first_name=name_parts[0] if name_parts else '',
                        last_name=name_parts[1] if len(name_parts) > 1 else '',
                        is_active=True,
                        is_staff=True,
                    )
                else:
                    portal_user.set_password(temporary_password)
                    update_fields = ['password']
                    if not portal_user.is_active:
                        portal_user.is_active = True
                        update_fields.append('is_active')
                    if not portal_user.is_staff:
                        portal_user.is_staff = True
                        update_fields.append('is_staff')
                    if update_fields:
                        portal_user.save(update_fields=update_fields)

                role = form.cleaned_data['role']
                role.user_set.add(portal_user)
                PortalAccessProfile.objects.update_or_create(
                    user=portal_user,
                    defaults={
                        'must_change_password': True,
                        'temporary_password_used': False,
                    },
                )
                volunteer.status = VolunteerSubmission.STATUS_ACCEPTED
                volunteer.assigned_event = form.cleaned_data['event']
                volunteer.portal_user = portal_user
                volunteer.save(update_fields=('status', 'assigned_event', 'portal_user'))

                login_url = request.build_absolute_uri(
                    f"{reverse('admin:login')}?next={reverse('management_portal:dashboard')}"
                )
                event_text = (
                    f'Assigned event: {volunteer.assigned_event.title}\n'
                    if volunteer.assigned_event
                    else 'No event assignment was selected.\n'
                )
                invitation = EmailMessage(
                    subject='Your PyData Kampala volunteer application is accepted',
                    body=(
                        f'Hello {volunteer.full_name},\n\n'
                        'Your volunteer application has been accepted. '
                        'Portal access has been set up for you.\n'
                        f'Portal role: {role.name}\n'
                        f'{event_text}\n'
                        f'Username: {portal_user.get_username()}\n'
                        f'Temporary one-time password: {temporary_password}\n\n'
                        'Sign in with this temporary password. It will be invalidated at first sign-in, '
                        'and you must set a new password before accessing the portal.\n'
                        f'Portal sign-in: {login_url}\n\n'
                        'If you leave the password update page before setting a new password, '
                        'ask the portal administrator to resend your access email. '
                        'If you did not expect this invitation, contact PyData Kampala.'
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=[volunteer.email],
                )
                if invitation.send(fail_silently=False) != 1:
                    raise RuntimeError('The email backend did not confirm delivery.')
        except (ImproperlyConfigured, RuntimeError):
            logger.exception('Could not send volunteer portal invitation.')
            messages.error(request, 'The invitation was not sent, and no account access changes were saved. Check the connected email account and try again.')
            volunteer.refresh_from_db()
        else:
            messages.success(request, f'{volunteer.full_name} was accepted, assigned to the selected role, and sent a portal access email.')
            return redirect('management_portal:volunteers')

    return render(request, 'management/volunteer_onboarding.html', {
        'volunteer': volunteer,
        'form': form,
    })


@login_required(login_url='admin:login')
def first_login_password(request):
    profile = PortalAccessProfile.objects.filter(user=request.user).first()
    if not profile or not profile.must_change_password:
        return redirect('admin:index')

    form = SetPasswordForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        profile.must_change_password = False
        profile.save(update_fields=('must_change_password',))
        update_session_auth_hash(request, user)
        messages.success(request, 'Your password has been updated.')
        return redirect('admin:index')

    return render(request, 'management/first_login_password.html', {
        'form': form,
    })


@superuser_required
def website_builder(request):
    return render(request, 'management/website_builder.html', {
        'pages': Page.objects.order_by('navigation_order', 'title'),
        'forms': WebsiteForm.objects.annotate(submission_count=Count('submissions')).order_by('title'),
    })


@superuser_required
def page_builder(request, page_id=None):
    page = get_object_or_404(Page, pk=page_id) if page_id else None

    if request.method == 'POST':
        code_mode = page is not None and request.POST.get('code_mode') == '1'
        if not code_mode:
            for field_name in ('title', 'heading', 'intro'):
                if not request.POST.get(field_name, '').strip():
                    messages.error(request, f'{field_name.replace("_", " ").title()} is required.')
                    return redirect(request.path)

        if page is None:
            page = Page()

        if code_mode:
            page.custom_html = request.POST.get('custom_html', '')
            page.custom_css = request.POST.get('custom_css', '')
            page.code_mode = True
        else:
            for field_name in (
                'title', 'slug', 'eyebrow', 'heading', 'intro', 'section_label',
                'section_heading', 'callout_heading', 'action_label',
                'navigation_label', 'custom_html', 'custom_css',
            ):
                setattr(page, field_name, request.POST.get(field_name, '').strip())

            action_route = request.POST.get('action_route', 'join').strip() or 'join'
            if action_route not in dict(PAGE_ACTION_ROUTE_CHOICES):
                messages.warning(request, 'The selected page action was invalid; it now points to the Join page.')
                action_route = 'join'
            page.action_route = action_route
            page.navigation_order = int(request.POST.get('navigation_order', 100) or 100)
            page.show_in_navigation = request.POST.get('show_in_navigation') == 'on'
            page.navigation_cta = request.POST.get('navigation_cta') == 'on'
            page.theme_primary = request.POST.get('theme_primary', '#1677b9')
            page.theme_accent = request.POST.get('theme_accent', '#f59e0b')
            page.theme_background = request.POST.get('theme_background', '#ffffff')
            page.code_mode = False
            try:
                page.builder_layout = json.loads(request.POST.get('builder_layout', '[]'))
            except json.JSONDecodeError:
                page.builder_layout = []

        page.is_published = (
            request.POST.get('publish_now') == '1'
            or request.POST.get('is_published') == 'on'
        )
        page.save()

        if not code_mode:
            page.sections.all().delete()
            titles = request.POST.getlist('section_title')
            descriptions = request.POST.getlist('section_description')
            for position, (title, description) in enumerate(zip(titles, descriptions)):
                title = title.strip()
                description = description.strip()
                if title or description:
                    PageSection.objects.create(
                        page=page,
                        title=title or f'Section {position + 1}',
                        description=description,
                        position=position,
                    )

        messages.success(request, f'Page "{page.title}" saved successfully.')
        redirect_url = reverse('management_portal:page-builder-edit', args=[page.pk])
        if code_mode:
            redirect_url += '#page-code-editor'
        return redirect(redirect_url)

    return render(request, 'management/page_builder.html', {
        'page': page,
        'code_mode_available': page is not None,
        'builder_layout_json': json.dumps(page.builder_layout if page else [
            {'type': 'hero'},
            {'type': 'cards'},
            {'type': 'callout'},
        ]),
        'action_route_choices': PAGE_ACTION_ROUTE_CHOICES,
    })


@superuser_required
def page_preview(request, page_id):
    page = get_object_or_404(Page, pk=page_id)
    return render(request, 'content_page.html', {
        'page': page,
        'built_page': True,
        'page_preview': True,
        'page_sections': page.sections.all(),
    })


@superuser_required
@require_POST
def page_builder_test_preview(request):
    title = request.POST.get('title', '').strip() or 'Untitled page'
    page = Page(
        title=title,
        slug=slugify(request.POST.get('slug', '').strip() or title) or 'preview',
        eyebrow=request.POST.get('eyebrow', '').strip(),
        heading=request.POST.get('heading', '').strip() or 'Your page heading',
        intro=request.POST.get('intro', '').strip() or 'Your introduction will appear here.',
        section_label=request.POST.get('section_label', '').strip(),
        section_heading=request.POST.get('section_heading', '').strip(),
        callout_heading=request.POST.get('callout_heading', '').strip(),
        action_label=request.POST.get('action_label', '').strip(),
        action_route='join',
        custom_html=request.POST.get('custom_html', ''),
        custom_css=request.POST.get('custom_css', ''),
        code_mode=request.POST.get('code_mode') == '1',
        is_published=False,
    )
    requested_action_route = request.POST.get('action_route', 'join').strip()
    if requested_action_route in dict(PAGE_ACTION_ROUTE_CHOICES):
        page.action_route = requested_action_route

    color_defaults = {
        'theme_primary': '#1677b9',
        'theme_accent': '#f59e0b',
        'theme_background': '#ffffff',
    }
    for field_name, default in color_defaults.items():
        color = request.POST.get(field_name, '').strip()
        if len(color) == 7 and color.startswith('#') and all(
            character in '0123456789abcdefABCDEF' for character in color[1:]
        ):
            setattr(page, field_name, color)
        else:
            setattr(page, field_name, default)

    try:
        layout = json.loads(request.POST.get('builder_layout', '[]'))
    except json.JSONDecodeError:
        layout = []
    allowed_components = {'hero', 'heading', 'text', 'cards', 'callout', 'form'}
    page.builder_layout = [
        {'type': component['type']}
        for component in layout
        if (
            isinstance(component, dict)
            and isinstance(component.get('type'), str)
            and component['type'] in allowed_components
        )
    ] if isinstance(layout, list) else []

    titles = request.POST.getlist('section_title')
    descriptions = request.POST.getlist('section_description')
    page_sections = []
    for position, (section_title, description) in enumerate(zip(titles, descriptions)):
        section_title = section_title.strip()
        description = description.strip()
        if section_title or description:
            page_sections.append(PageSection(
                title=section_title or f'Section {position + 1}',
                description=description,
                position=position,
            ))

    return render(request, 'content_page.html', {
        'page': page,
        'page_sections': page_sections,
        'built_page': True,
        'page_preview': True,
    })


@superuser_required
def form_builder(request, form_id=None):
    website_form = get_object_or_404(WebsiteForm, pk=form_id) if form_id else None

    if request.method == 'POST':
        code_mode = website_form is not None and request.POST.get('code_mode') == '1'
        title = request.POST.get('title', '').strip()
        slug = request.POST.get('slug', '').strip()
        if not code_mode and (not title or not slug):
            messages.error(request, 'Title and slug are required.')
            return redirect(request.path)

        if website_form is None:
            website_form = WebsiteForm()

        if code_mode:
            website_form.custom_html = request.POST.get('custom_html', '')
            website_form.custom_css = request.POST.get('custom_css', '')
            website_form.code_mode = True
        else:
            website_form.title = title
            website_form.slug = slug
            website_form.description = request.POST.get('description', '').strip()
            website_form.submit_label = request.POST.get('submit_label', 'Submit').strip() or 'Submit'
            website_form.success_message = request.POST.get(
                'success_message',
                'Thank you. Your response has been submitted.',
            ).strip()
            website_form.is_published = (
                request.POST.get('is_published') == 'on'
                or request.POST.get('publish_now') == '1'
            )
            website_form.theme_primary = request.POST.get('theme_primary', '#1677b9')
            website_form.theme_accent = request.POST.get('theme_accent', '#f59e0b')
            website_form.theme_background = request.POST.get('theme_background', '#ffffff')
            website_form.custom_html = request.POST.get('custom_html', '')
            website_form.custom_css = request.POST.get('custom_css', '')
            website_form.code_mode = False
            try:
                website_form.builder_layout = json.loads(request.POST.get('builder_layout', '[]'))
            except json.JSONDecodeError:
                website_form.builder_layout = []

        if code_mode and request.POST.get('publish_now') == '1':
            website_form.is_published = True
        website_form.save()

        if not code_mode:
            website_form.fields.all().delete()
            labels = request.POST.getlist('field_label')
            field_types = request.POST.getlist('field_type')
            placeholders = request.POST.getlist('field_placeholder')
            choices = request.POST.getlist('field_choices')
            required_values = set(request.POST.getlist('field_required'))
            for position, label in enumerate(labels):
                label = label.strip()
                if not label:
                    continue
                WebsiteFormField.objects.create(
                    form=website_form,
                    label=label,
                    field_type=field_types[position] if position < len(field_types) else 'text',
                    placeholder=placeholders[position] if position < len(placeholders) else '',
                    choices=choices[position].strip() if position < len(choices) else '',
                    required=str(position) in required_values,
                    position=position,
                )

        messages.success(request, f'Form "{website_form.title}" saved successfully.')
        redirect_url = reverse('management_portal:form-builder-edit', args=[website_form.pk])
        if code_mode:
            redirect_url += '#form-code-editor'
        return redirect(redirect_url)

    return render(request, 'management/form_builder.html', {
        'website_form': website_form,
        'code_mode_available': website_form is not None,
        'builder_layout_json': json.dumps(website_form.builder_layout if website_form else [
            {'type': 'form'},
        ]),
    })


@superuser_required
def form_preview(request, form_id):
    website_form = get_object_or_404(WebsiteForm, pk=form_id)
    return render(request, 'website_form.html', {
        'website_form': website_form,
        'form_fields': website_form.fields.all(),
        'form_preview': True,
        'show_preview_notice': True,
    })


@superuser_required
@require_POST
def form_builder_test_preview(request):
    title = request.POST.get('title', '').strip() or 'Your form title'
    website_form = WebsiteForm(
        title=title,
        slug=slugify(request.POST.get('slug', '').strip() or title) or 'preview',
        description=request.POST.get('description', '').strip(),
        submit_label=request.POST.get('submit_label', '').strip() or 'Submit',
        success_message=(
            request.POST.get('success_message', '').strip()
            or 'Thank you. Your response has been submitted.'
        ),
        code_mode=request.POST.get('code_mode') == '1',
        custom_html=request.POST.get('custom_html', ''),
        custom_css=request.POST.get('custom_css', ''),
        is_published=False,
    )
    color_defaults = {
        'theme_primary': '#1677b9',
        'theme_accent': '#f59e0b',
        'theme_background': '#ffffff',
    }
    for field_name, default in color_defaults.items():
        color = request.POST.get(field_name, '').strip()
        if len(color) == 7 and color.startswith('#') and all(
            character in '0123456789abcdefABCDEF' for character in color[1:]
        ):
            setattr(website_form, field_name, color)
        else:
            setattr(website_form, field_name, default)

    labels = request.POST.getlist('field_label')
    field_types = request.POST.getlist('field_type')
    placeholders = request.POST.getlist('field_placeholder')
    choices = request.POST.getlist('field_choices')
    required_values = set(request.POST.getlist('field_required'))
    allowed_field_types = dict(WebsiteFormField.FIELD_TYPE_CHOICES)
    form_fields = []
    for position, label in enumerate(labels):
        label = label.strip()
        if not label:
            continue
        field_type = field_types[position] if position < len(field_types) else 'text'
        if field_type not in allowed_field_types:
            field_type = 'text'
        form_fields.append(WebsiteFormField(
            label=label,
            field_type=field_type,
            placeholder=placeholders[position] if position < len(placeholders) else '',
            choices=choices[position] if position < len(choices) else '',
            required=str(position) in required_values,
            position=position,
        ))

    return render(request, 'website_form.html', {
        'website_form': website_form,
        'form_fields': form_fields,
        'form_preview': True,
    })


@superuser_required
def form_submissions(request, form_id):
    website_form = get_object_or_404(WebsiteForm, pk=form_id)
    form_fields = list(website_form.fields.all())
    page = Paginator(website_form.submissions.all(), 25).get_page(request.GET.get('page', 1))
    field_labels = [field.label for field in form_fields]
    for submission in page.object_list:
        for label in submission.data:
            if label not in field_labels:
                field_labels.append(label)
    rows = [
        {
            'submission': submission,
            'values': [submission.data.get(label, '') for label in field_labels],
        }
        for submission in page.object_list
    ]
    return render(request, 'management/form_submissions.html', {
        'website_form': website_form,
        'field_labels': field_labels,
        'page': page,
        'rows': rows,
    })


@superuser_required
def form_submission_detail(request, form_id, submission_id):
    website_form = get_object_or_404(WebsiteForm, pk=form_id)
    submission = get_object_or_404(
        FormSubmission,
        pk=submission_id,
        form=website_form,
    )
    return render(request, 'management/form_submission_detail.html', {
        'website_form': website_form,
        'submission': submission,
    })
