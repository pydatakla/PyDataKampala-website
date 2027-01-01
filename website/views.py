import csv
import calendar
import logging
import uuid
from datetime import date, datetime, timedelta, timezone as datetime_timezone
from urllib.parse import quote_plus

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.core.mail import EmailMessage
from django.db.models import Prefetch, Q
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from management_portal.roles import EVENTS_MANAGER_ROLE, user_has_any_portal_role
from .forms import ProposalSubmissionForm, RSVPForm, TicketCheckoutForm, VolunteerSubmissionForm
from .meetup import MeetupAPIError, get_upcoming_events as get_upcoming_meetup_events, is_configured as meetup_is_configured
from .models import Attendance, Event, EventGalleryImage, FormSubmission, Page, RSVP, Sponsor, WebsiteForm


logger = logging.getLogger(__name__)


PAGE_CONTENT = {
    'about': {
        'title': 'About',
        'eyebrow': 'About PyData Kampala',
        'heading': 'Welcome',
        'intro': 'PyData Kampala brings together people who work with or are curious about data, Python, and open source.',
        'section_label': 'Our approach',
        'section_heading': 'A community shaped by sharing.',
        'sections': [
            {
                'title': 'Open to every level',
                'description': 'Whether you are taking your first steps or have years of experience, your questions and perspective belong here.',
            },
            {
                'title': 'Learn by sharing',
                'description': 'Talks, discussion, and practical knowledge help turn individual experience into community learning.',
            },
            {
                'title': 'Rooted in Kampala',
                'description': 'We make space for local experiences and ideas across Uganda’s data and technology community.',
            },
        ],
        'callout_heading': 'Curious about the people who make up this community?',
        'action_label': 'Meet the community',
        'action_route': 'community',
    },
    'community': {
        'title': 'Community',
        'eyebrow': 'People make PyData',
        'heading': 'A community grows when everyone can contribute.',
        'intro': 'Students, practitioners, researchers, and curious learners come together around Python, data, and open-source ideas.',
        'section_label': 'A place for you',
        'section_heading': 'Different backgrounds. Shared curiosity.',
        'sections': [
            {
                'title': 'Learners',
                'description': 'Build confidence, ask questions, and learn alongside people at different stages of their journey.',
            },
            {
                'title': 'Practitioners',
                'description': 'Share techniques, lessons, and challenges from your work with data and software.',
            },
            {
                'title': 'Open-source contributors',
                'description': 'Explore collaborative ways to improve tools, share knowledge, and support the wider ecosystem.',
            },
        ],
        'callout_heading': 'Bring your curiosity and find your place here.',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
    'events': {
        'title': 'Events',
        'eyebrow': 'Meet, learn, contribute',
        'heading': 'Good things happen when we get together.',
        'intro': 'PyData Kampala events are a way to exchange ideas, learn from one another, and connect with people working across data and Python.',
        'section_label': 'Ways to take part',
        'section_heading': 'Make the next gathering yours.',
        'sections': [
            {
                'title': 'Join the conversation',
                'description': 'Come ready to listen, ask questions, and connect with others who are exploring similar topics.',
            },
            {
                'title': 'Share an idea',
                'description': 'A lesson learned, a project in progress, or a question can all start a useful community discussion.',
            },
            {
                'title': 'Help shape events',
                'description': 'Suggest topics and formats that make community gatherings more useful and welcoming.',
            },
        ],
        'callout_heading': 'Have an idea for a talk or activity?',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
    'resources': {
        'title': 'Explore PyData',
        'eyebrow': 'Explore the ecosystem',
        'heading': 'Tools and ideas are better when knowledge is shared.',
        'intro': 'PyData connects people exploring Python, data science, and open-source software across the data journey.',
        'section_label': 'Topics we explore',
        'section_heading': 'A broad toolkit for working with data.',
        'sections': [
            {
                'title': 'Python',
                'description': 'Explore the language and workflows used to analyze data, automate tasks, and build useful tools.',
            },
            {
                'title': 'Data science',
                'description': 'Share approaches for understanding data, testing ideas, and communicating findings.',
            },
            {
                'title': 'Open source',
                'description': 'Learn from open tools and take part in the collaborative work that makes them possible.',
            },
        ],
        'callout_heading': 'Want to explore these topics with others?',
        'action_label': 'See events',
        'action_route': 'events',
    },
    'join': {
        'title': 'Get involved',
        'eyebrow': 'Your next step',
        'heading': 'Bring your curiosity. Help shape the community.',
        'intro': 'There are many ways to take part in PyData Kampala, whether you are ready to share an idea or simply want to learn.',
        'section_label': 'Start where you are',
        'section_heading': 'A few ways to get involved.',
        'sections': [
            {
                'title': 'Attend and participate',
                'description': 'Join a gathering, meet other members, and contribute questions or ideas to the conversation.',
            },
            {
                'title': 'Share what you know',
                'description': 'Offer a short talk, demonstrate a project, or share a useful lesson from your work.',
            },
            {
                'title': 'Help the community grow',
                'description': 'Suggest a topic, welcome new people, or help make a future activity happen.',
            },
        ],
        'callout_heading': 'Start by finding an event that interests you.',
        'action_label': 'Explore events',
        'action_route': 'events',
    },
    'meetups': {
        'title': 'Monthly Meetups',
        'eyebrow': 'Explore together',
        'heading': 'Fresh ideas and shared learning, every month.',
        'intro': 'PyData Kampala meetups bring people together to explore data science, statistics, machine learning, AI, and the tools behind them.',
        'section_label': 'What to expect',
        'section_heading': 'Learn through talks, demos, and discussion.',
        'sections': [
            {
                'title': 'Community talks',
                'description': 'Hear local practitioners share techniques, projects, and lessons from their work with data.',
            },
            {
                'title': 'Practical demonstrations',
                'description': 'Explore tools and workflows through demonstrations, including R techniques and statistical computing.',
            },
            {
                'title': 'Open discussion',
                'description': 'Ask questions, exchange perspectives, and connect with others interested in data and technology.',
            },
        ],
        'callout_heading': 'Join the next meetup and learn with the community.',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
    'open-source': {
        'title': 'Open-Source & Local Projects',
        'eyebrow': 'Collaborate and build',
        'heading': 'Use open tools to work on locally meaningful challenges.',
        'intro': 'Collaborate on R packages, statistical projects, and locally relevant datasets while growing your skills alongside other practitioners.',
        'section_label': 'Build together',
        'section_heading': 'Turn shared ideas into useful work.',
        'sections': [
            {
                'title': 'Contribute to R packages',
                'description': 'Learn how to collaborate on open-source R tools, improve documentation, and share reusable code.',
            },
            {
                'title': 'Explore local datasets',
                'description': 'Work with locally relevant data and make useful resources easier for the community to discover and use.',
            },
            {
                'title': 'Apply data to real challenges',
                'description': 'Bring statistical computing and data science to questions that matter to people and organizations in the region.',
            },
        ],
        'callout_heading': 'Have an idea or project you would like to share?',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
}


def home(request):
    today = timezone.localdate()
    active_events = Event.objects.filter(is_published=True).filter(
        Q(end_date__gte=today) | Q(end_date__isnull=True, start_date__gte=today)
    )
    featured_event = active_events.filter(show_on_homepage=True).order_by(
        'start_date', 'start_time', 'title'
    ).first()
    upcoming_events = active_events.exclude(pk=featured_event.pk).order_by(
        'start_date', 'start_time', 'title'
    ) if featured_event else active_events.order_by(
        'start_date', 'start_time', 'title'
    )
    previous_events = Event.objects.filter(
        is_published=True,
    ).filter(
        Q(end_date__lt=today) | Q(end_date__isnull=True, start_date__lt=today)
    ).prefetch_related('gallery_images').order_by(
        '-start_date', '-start_time', 'title',
    )[:8]
    return render(request, 'home.html', {
        'featured_event': featured_event,
        'upcoming_events': upcoming_events,
        'previous_events': previous_events,
        'homepage_sponsors': Sponsor.objects.filter(
            is_active=True,
        ),
    })


def sponsor_page(request):
    return render(request, 'sponsors.html', {
        'sponsors': Sponsor.objects.filter(is_active=True),
    })


def _upcoming_events_for_category(category):
    today = timezone.localdate()
    return Event.objects.filter(
        is_published=True,
        category=category,
    ).filter(
        Q(end_date__gte=today) | Q(end_date__isnull=True, start_date__gte=today)
    ).order_by('start_date', 'start_time', 'title')


def content_page(request, page_slug):
    built_page = Page.objects.filter(slug=page_slug, is_published=True).first()
    context = {}
    if built_page:
        context.update({
            'page': built_page,
            'page_sections': built_page.sections.all(),
            'built_page': True,
        })
    else:
        context['page'] = PAGE_CONTENT[page_slug]
        context['page_sections'] = PAGE_CONTENT[page_slug]['sections']

    if page_slug == 'about':
        context['about_page'] = True
    if page_slug == 'join':
        context.update({
            'join_page': True,
            'join_heading': 'Learn, share, and grow with PyData Kampala.',
            'meetup_group_url': f'https://www.meetup.com/{settings.MEETUP_GROUP_URLNAME}/',
        })
    if page_slug == 'open-source':
        context.update({
            'open_source_page': True,
            'open_source_events': _upcoming_events_for_category(Event.CATEGORY_OPEN_SOURCE),
        })
    if page_slug == 'community':
        context['community_page'] = True
        context['community_page_sponsors'] = Sponsor.objects.filter(
            is_active=True,
            show_on_community_page=True,
        )
    if page_slug == 'meetups':
        context.update({
            'meetup_page': True,
            'meetup_group_url': f'https://www.meetup.com/{settings.MEETUP_GROUP_URLNAME}/events/',
            'meetup_events': [],
            'meetup_feed_status': 'not_configured',
        })
        if meetup_is_configured():
            try:
                context['meetup_events'] = get_upcoming_meetup_events()
                context['meetup_feed_status'] = 'loaded'
            except MeetupAPIError:
                logger.exception('Could not load upcoming events from Meetup.')
                context['meetup_feed_status'] = 'unavailable'

    return render(request, 'content_page.html', context)


def website_page(request, slug):
    page = get_object_or_404(Page, slug=slug, is_published=True)
    return render(request, 'content_page.html', {
        'page': page,
        'page_sections': page.sections.all(),
        'built_page': True,
    })


def pydata_resources(request):
    return redirect('https://pydata.org/')


def events(request):
    today = timezone.localdate()
    upcoming_events = Event.objects.filter(
        is_published=True,
    ).filter(
        Q(end_date__gte=today) | Q(end_date__isnull=True, start_date__gte=today)
    ).order_by('start_date', 'start_time', 'title')

    past_events = Event.objects.filter(
        is_published=True,
    ).filter(
        Q(end_date__lt=today) | Q(end_date__isnull=True, start_date__lt=today)
    ).filter(
        Q(youtube_recording_url__gt='')
        | Q(event_type=Event.EVENT_TYPE_PHYSICAL, gallery_images__isnull=False)
    ).distinct().order_by('-start_date', '-start_time', 'title')

    return render(request, 'calendar.html', {
        'events': upcoming_events,
        'past_events': past_events,
    })


def call_for_proposals(request):
    today = timezone.localdate()
    open_calls = Event.objects.filter(
        is_published=True,
        call_for_proposals=True,
    ).filter(
        Q(proposal_deadline__isnull=True) | Q(proposal_deadline__gte=today)
    ).order_by('proposal_deadline', 'start_date', 'title')

    try:
        selected_year = int(request.GET.get('year', today.year))
        selected_month = int(request.GET.get('month', today.month))
        if not 1 <= selected_month <= 12:
            raise ValueError
    except (TypeError, ValueError):
        selected_year, selected_month = today.year, today.month

    first_day = date(selected_year, selected_month, 1)
    _, days_in_month = calendar.monthrange(selected_year, selected_month)
    month_deadlines = {
        deadline.proposal_deadline.day: deadline
        for deadline in open_calls
        if deadline.proposal_deadline
        and deadline.proposal_deadline.year == selected_year
        and deadline.proposal_deadline.month == selected_month
    }
    calendar_cells = []
    weekday_offset = first_day.weekday()
    for _ in range(weekday_offset):
        calendar_cells.append(None)
    for day in range(1, days_in_month + 1):
        calendar_cells.append({
            'day': day,
            'deadline': month_deadlines.get(day),
        })
    while len(calendar_cells) % 7:
        calendar_cells.append(None)

    if selected_month == 1:
        previous_month, previous_year = 12, selected_year - 1
    else:
        previous_month, previous_year = selected_month - 1, selected_year
    if selected_month == 12:
        next_month, next_year = 1, selected_year + 1
    else:
        next_month, next_year = selected_month + 1, selected_year

    month_name = first_day.strftime('%B %Y')
    return render(request, 'call_for_proposals.html', {
        'open_calls': open_calls,
        'calendar_cells': calendar_cells,
        'month_deadlines': month_deadlines,
        'month_name': month_name,
        'selected_year': selected_year,
        'selected_month': selected_month,
        'previous_month': previous_month,
        'previous_year': previous_year,
        'next_month': next_month,
        'next_year': next_year,
    })


def submit_proposal(request):
    today = timezone.localdate()
    open_calls = Event.objects.filter(
        is_published=True,
        call_for_proposals=True,
    ).filter(
        Q(proposal_deadline__isnull=True) | Q(proposal_deadline__gte=today)
    ).order_by('proposal_deadline', 'start_date', 'title')

    event_id = request.GET.get('event')
    initial = {'event': event_id} if event_id else None
    form = ProposalSubmissionForm(request.POST or None, initial=initial)
    form.fields['event'].queryset = open_calls
    submitted = False
    if request.method == 'POST' and form.is_valid():
        form.save()
        submitted = True
        form = ProposalSubmissionForm(initial={'event': event_id} if event_id else None)
        form.fields['event'].queryset = open_calls

    return render(request, 'submit_proposal.html', {
        'form': form,
        'open_calls': open_calls,
        'submitted': submitted,
        'selected_event_id': event_id,
    })


def volunteer(request):
    form = VolunteerSubmissionForm(request.POST or None)
    submitted = False
    if request.method == 'POST' and form.is_valid():
        form.save()
        submitted = True
        form = VolunteerSubmissionForm()
    return render(request, 'volunteer.html', {'form': form, 'submitted': submitted})


def _event_is_active(event, today):
    return event.end_date >= today if event.end_date else event.start_date >= today


def _event_cart_rows(request, event):
    carts = request.session.get('event_carts', {})
    cart = carts.get(str(event.pk), {})
    rows = []
    active_packages = {
        str(package.pk): package
        for package in event.ticket_packages.filter(is_active=True)
    }

    for package_id, raw_quantity in cart.items():
        try:
            quantity = int(raw_quantity)
        except (TypeError, ValueError):
            continue
        if not 1 <= quantity <= 10:
            continue

        if package_id == 'free':
            if event.ticket_type != Event.TICKET_TYPE_FREE or active_packages:
                continue
            package = None
            name, price, currency = 'Free admission', 0, 'UGX'
            available = None
        else:
            package = active_packages.get(package_id)
            if package is None:
                continue
            name, price, currency = package.name, package.price, package.currency
            sold = package.rsvps.filter(status='registered').count()
            available = (
                max(package.quantity_available - sold, 0)
                if package.quantity_available is not None else None
            )
        rows.append({
            'key': package_id,
            'package': package,
            'name': name,
            'price': price,
            'currency': currency,
            'quantity': quantity,
            'line_total': price * quantity,
            'available': available,
        })

    return rows


def _calendar_text(value):
    return (
        str(value)
        .replace('\\', '\\\\')
        .replace(';', '\\;')
        .replace(',', '\\,')
        .replace('\r\n', '\\n')
        .replace('\n', '\\n')
        .replace('\r', '\\n')
    )


def _event_calendar_invite(event, request):
    now_utc = timezone.now().astimezone(datetime_timezone.utc)
    if event.start_time:
        start = datetime.combine(event.start_date, event.start_time)
        end_date = event.end_date or event.start_date
        if event.end_time:
            end = datetime.combine(end_date, event.end_time)
        elif event.end_date:
            end = datetime.combine(end_date, event.start_time)
        else:
            end = start + timedelta(hours=1)
        if end <= start:
            end = start + timedelta(hours=1)
        local_timezone = timezone.get_default_timezone()
        start_value = timezone.make_aware(start, local_timezone).astimezone(datetime_timezone.utc)
        end_value = timezone.make_aware(end, local_timezone).astimezone(datetime_timezone.utc)
        date_lines = [
            f'DTSTART:{start_value.strftime("%Y%m%dT%H%M%SZ")}',
            f'DTEND:{end_value.strftime("%Y%m%dT%H%M%SZ")}',
        ]
    else:
        end_date = event.end_date or event.start_date
        date_lines = [
            f'DTSTART;VALUE=DATE:{event.start_date.strftime("%Y%m%d")}',
            f'DTEND;VALUE=DATE:{(end_date + timedelta(days=1)).strftime("%Y%m%d")}',
        ]

    location = event.location
    description_parts = [event.summary]
    if event.description:
        description_parts.append(event.description)
    if event.online_meeting_url:
        description_parts.append(f'Join online: {event.online_meeting_url}')
        if event.event_type == Event.EVENT_TYPE_ONLINE:
            location = event.online_meeting_url
    map_link = event.map_url if event.event_type in (
        Event.EVENT_TYPE_PHYSICAL,
        Event.EVENT_TYPE_HYBRID,
    ) else ''
    if not map_link and event.location and event.event_type in (
        Event.EVENT_TYPE_PHYSICAL,
        Event.EVENT_TYPE_HYBRID,
    ):
        map_link = f'https://www.google.com/maps/search/?api=1&query={quote_plus(event.location)}'
    if map_link:
        description_parts.append(f'Map: {map_link}')
    event_url = request.build_absolute_uri(event.get_absolute_url())
    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//PyData Kampala//Event Ticket//EN',
        'CALSCALE:GREGORIAN',
        'METHOD:PUBLISH',
        'BEGIN:VEVENT',
        f'UID:{uuid.uuid4()}@pydatakampala.org',
        f'DTSTAMP:{now_utc.strftime("%Y%m%dT%H%M%SZ")}',
        *date_lines,
        f'SUMMARY:{_calendar_text(event.title)}',
        f'DESCRIPTION:{_calendar_text(chr(10).join(description_parts))}',
        f'LOCATION:{_calendar_text(location)}',
        f'URL:{event_url}',
        'BEGIN:VALARM',
        'TRIGGER:-PT15M',
        'ACTION:DISPLAY',
        f'DESCRIPTION:{_calendar_text("Reminder: " + event.title)}',
        'END:VALARM',
        'END:VEVENT',
        'END:VCALENDAR',
        '',
    ]
    return '\r\n'.join(lines)


def add_ticket_to_cart(request, slug):
    event = get_object_or_404(Event, slug=slug, is_published=True)
    if request.method != 'POST' or not _event_is_active(event, timezone.localdate()):
        return redirect(event.get_absolute_url())
    package_id = request.POST.get('ticket_package', '')
    try:
        quantity = int(request.POST.get('quantity', '1'))
    except ValueError:
        quantity = 0
    active_packages = event.ticket_packages.filter(is_active=True)
    if package_id == 'free' and event.ticket_type == Event.TICKET_TYPE_FREE and not active_packages.exists():
        package = None
    else:
        package = get_object_or_404(active_packages, pk=package_id)
        if event.ticket_type == Event.TICKET_TYPE_FREE and package.price > 0:
            messages.error(request, 'Paid ticket packages cannot be added to a free event.')
            return redirect(event.get_absolute_url())
    if quantity < 1 or quantity > 10:
        messages.error(request, 'Choose between 1 and 10 tickets.')
        return redirect(event.get_absolute_url())
    carts = request.session.get('event_carts', {})
    cart = carts.setdefault(str(event.pk), {})
    key = str(package.pk) if package else 'free'
    try:
        existing_quantity = int(cart.get(key, 0))
    except (TypeError, ValueError):
        existing_quantity = 0
    if existing_quantity + quantity > 10:
        messages.error(request, 'You can add up to 10 tickets per package.')
        return redirect(event.get_absolute_url())
    if package and package.quantity_available is not None:
        sold = package.rsvps.filter(status='registered').count()
        if sold + existing_quantity + quantity > package.quantity_available:
            remaining = max(package.quantity_available - sold - existing_quantity, 0)
            messages.error(request, f'Only {remaining} tickets remain for {package.name}.')
            return redirect(event.get_absolute_url())
    cart[key] = existing_quantity + quantity
    carts[str(event.pk)] = cart
    request.session['event_carts'] = carts
    request.session['open_ticket_cart'] = True
    return redirect(event.get_absolute_url())


def remove_ticket_from_cart(request, slug):
    event = get_object_or_404(Event, slug=slug, is_published=True)
    if request.method == 'POST':
        carts = request.session.get('event_carts', {})
        cart = carts.get(str(event.pk), {})
        cart.pop(request.POST.get('package_key', ''), None)
        carts[str(event.pk)] = cart
        request.session['event_carts'] = carts
        request.session['open_ticket_cart'] = True
    return redirect(event.get_absolute_url())


def ticket_checkout(request, slug):
    event = get_object_or_404(Event, slug=slug, is_published=True)
    if not _event_is_active(event, timezone.localdate()):
        messages.error(request, 'Ticket checkout for this event has ended.')
        return redirect('events')

    cart_rows = _event_cart_rows(request, event)
    totals_by_currency = {}
    for row in cart_rows:
        totals_by_currency[row['currency']] = (
            totals_by_currency.get(row['currency'], 0) + row['line_total']
        )
    totals = [
        {'currency': currency, 'amount': amount}
        for currency, amount in sorted(totals_by_currency.items())
    ]
    is_paid = event.ticket_type == Event.TICKET_TYPE_PAID
    form = TicketCheckoutForm(request.POST or None)

    if request.method == 'POST' and is_paid:
        messages.error(request, 'Paid checkout is unavailable until a payment provider is configured.')
    elif request.method == 'POST' and form.is_valid():
        if not cart_rows:
            messages.error(request, 'Your cart is empty or no longer available.')
        else:
            created_rsvps = []
            with transaction.atomic():
                locked_packages = {}
                for row in cart_rows:
                    package = row['package']
                    if package is not None:
                        package = TicketPackage.objects.select_for_update().get(pk=package.pk)
                        locked_packages[package.pk] = package
                        sold = package.rsvps.filter(status='registered').count()
                        if package.quantity_available is not None and sold + row['quantity'] > package.quantity_available:
                            messages.error(request, f'Only {max(package.quantity_available - sold, 0)} tickets remain for {package.name}.')
                            return render(request, 'ticket_checkout.html', {
                                'event': event, 'form': form, 'cart_rows': cart_rows,
                                'totals': totals, 'is_paid': is_paid,
                            })
                details = form.cleaned_data
                for row in cart_rows:
                    package = locked_packages.get(row['package'].pk) if row['package'] else None
                    for _ in range(row['quantity']):
                        created_rsvps.append(RSVP.objects.create(
                            event=event,
                            ticket_package=package,
                            full_name=details['full_name'],
                            email=details['email'],
                            organization=details['organization'],
                            message=details['message'],
                        ))

            ticket_rows = [{
                'code': f'PDK-{rsvp.pk:05d}',
                'name': rsvp.full_name,
                'email': rsvp.email,
                'package': rsvp.ticket_package.name if rsvp.ticket_package else 'Free admission',
                'price': (
                    f'{rsvp.ticket_package.currency} {rsvp.ticket_package.price}'
                    if rsvp.ticket_package else 'Free'
                ),
            } for rsvp in created_rsvps]
            time_line = f"Time: {event.start_time.strftime('%I:%M %p')}\n" if event.start_time else ''
            location_line = (
                f'Location: {event.location}\n'
                if event.location and event.event_type in (
                    Event.EVENT_TYPE_PHYSICAL,
                    Event.EVENT_TYPE_HYBRID,
                ) else ''
            )
            event_type_line = f'Event format: {event.get_event_type_display()}\n'
            map_link = event.map_url if event.event_type in (
                Event.EVENT_TYPE_PHYSICAL,
                Event.EVENT_TYPE_HYBRID,
            ) else ''
            if not map_link and event.location and event.event_type in (
                Event.EVENT_TYPE_PHYSICAL,
                Event.EVENT_TYPE_HYBRID,
            ):
                map_link = f'https://www.google.com/maps/search/?api=1&query={quote_plus(event.location)}'
            map_line = f'Map: {map_link}\n' if map_link else ''
            online_line = (
                f'Join online: {event.online_meeting_url}\n'
                if event.online_meeting_url else ''
            )
            ticket_lines = '\n'.join(
                f"{ticket['package']} — {ticket['code']}" for ticket in ticket_rows
            )
            try:
                ticket_email = EmailMessage(
                    f'Your PyData Kampala tickets: {event.title}',
                    (
                        f"Hello {details['full_name']},\n\n"
                        f"Your free tickets for {event.title} are confirmed.\n"
                        f"Date: {event.start_date.strftime('%A, %d %B %Y')}\n"
                        f'{time_line}{event_type_line}{location_line}{map_line}{online_line}\n'
                        f'{ticket_lines}\n'
                        'Please present your ticket code at the event. An event reminder is attached to add to your calendar.\n'
                    ),
                    None,
                    [details['email']],
                )
                ticket_email.attach(
                    'pydata-kampala-event.ics',
                    _event_calendar_invite(event, request),
                    'text/calendar; method=PUBLISH; charset=UTF-8',
                )
                email_sent = ticket_email.send(fail_silently=False) == 1
            except Exception:
                logger.exception('Could not email free event tickets for event %s.', event.pk)
                email_sent = False

            request.session['rsvp_tickets'] = {
                'event_title': event.title,
                'date': event.start_date.strftime('%A, %d %B %Y'),
                'time': event.start_time.strftime('%I:%M %p') if event.start_time else '',
                'location': event.location,
                'tickets': ticket_rows,
                'email_sent': email_sent,
            }
            carts = request.session.get('event_carts', {})
            carts.pop(str(event.pk), None)
            request.session['event_carts'] = carts
            return redirect(event.get_absolute_url())

    return render(request, 'ticket_checkout.html', {
        'event': event,
        'form': form,
        'cart_rows': cart_rows,
        'totals': totals,
        'is_paid': is_paid,
    })


def event_detail(request, slug):
    event = get_object_or_404(
        Event.objects.prefetch_related(
            Prefetch('sponsors', queryset=Sponsor.objects.filter(is_active=True)),
            'gallery_images',
        ),
        slug=slug,
        is_published=True,
    )
    if not _event_is_active(event, timezone.localdate()):
        if _event_has_post_event_content(event):
            return redirect('event-recap', slug=event.slug)
        return redirect('events')
    packages = []
    for package in event.ticket_packages.filter(is_active=True):
        sold = package.rsvps.filter(status='registered').count()
        available = (
            max(package.quantity_available - sold, 0)
            if package.quantity_available is not None else None
        )
        packages.append({'package': package, 'available': available})
    cart_rows = _event_cart_rows(request, event)
    cart_quantity = sum(row['quantity'] for row in cart_rows)
    tickets = request.session.pop('rsvp_tickets', None)
    show_cart_modal = request.session.pop('open_ticket_cart', False)
    map_link = event.map_url if event.event_type in (
        Event.EVENT_TYPE_PHYSICAL,
        Event.EVENT_TYPE_HYBRID,
    ) else ''
    if not map_link and event.location and event.event_type in (
        Event.EVENT_TYPE_PHYSICAL,
        Event.EVENT_TYPE_HYBRID,
    ):
        map_link = f'https://www.google.com/maps/search/?api=1&query={quote_plus(event.location)}'
    return render(request, 'event_rsvp.html', {
        'event': event,
        'event_topics': [topic.strip() for topic in event.topics.split(',') if topic.strip()],
        'map_link': map_link,
        'packages': packages,
        'cart_rows': cart_rows,
        'cart_quantity': cart_quantity,
        'show_cart_modal': show_cart_modal,
        'tickets': tickets,
    })


def _event_has_post_event_content(event):
    return bool(
        event.post_event_recap
        or event.youtube_recording_url
        or (
            event.event_type == Event.EVENT_TYPE_PHYSICAL
            and event.gallery_images.exists()
        )
    )


def event_recap(request, slug):
    event = get_object_or_404(
        Event.objects.prefetch_related('gallery_images'),
        slug=slug,
        is_published=True,
    )
    if (event.end_date or event.start_date) >= timezone.localdate():
        raise Http404

    gallery_images = (
        event.gallery_images.all()
        if event.event_type == Event.EVENT_TYPE_PHYSICAL
        else EventGalleryImage.objects.none()
    )
    return render(request, 'event_recap.html', {
        'event': event,
        'gallery_images': gallery_images,
    })


def r_community(request):
    return render(request, 'r_community.html', {
        'events': _upcoming_events_for_category(Event.CATEGORY_R_COMMUNITY),
    })


def attendance_admin(request):
    event_id = request.GET.get('event')
    rsvp_status = request.GET.get('rsvp_status')
    attendance_status = request.GET.get('attendance_status')
    query = request.GET.get('q', '').strip()

    registrations = RSVP.objects.select_related('event', 'attendance').select_related('event')

    if event_id:
        registrations = registrations.filter(event_id=event_id)
    if rsvp_status:
        registrations = registrations.filter(status=rsvp_status)
    if attendance_status:
        if attendance_status == 'not_checked_in':
            registrations = registrations.filter(
                Q(attendance__status=attendance_status) | Q(attendance__isnull=True)
            )
        else:
            registrations = registrations.filter(attendance__status=attendance_status)
    if query:
        registrations = registrations.filter(
            Q(full_name__icontains=query)
            | Q(email__icontains=query)
            | Q(event__title__icontains=query)
            | Q(organization__icontains=query)
        )

    registrations = registrations.order_by('event__start_date', 'full_name')

    if request.method == 'POST':
        action = request.POST.get('action')
        rsvp_ids = request.POST.getlist('rsvp_ids')

        if action in ('attended', 'absent', 'check_in'):
            status = Attendance.STATUS_ATTENDED if action in ('attended', 'check_in') else Attendance.STATUS_ABSENT
            updated = 0
            for rsvp in RSVP.objects.filter(pk__in=rsvp_ids).select_related('event'):
                attendance, created = Attendance.objects.update_or_create(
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
        elif action == 'export':
            return export_attendance_csv(registrations)

        redirect_url = request.path
        params = request.GET.urlencode()
        return redirect(f'{redirect_url}?{params}' if params else redirect_url)

    if request.GET.get('export') == 'csv':
        return export_attendance_csv(registrations)

    selected_event = Event.objects.filter(pk=event_id).first() if event_id else None
    if selected_event:
        selected_registrations = RSVP.objects.filter(event=selected_event)
    else:
        selected_registrations = RSVP.objects.all()

    total_registered = selected_registrations.count()
    attended = Attendance.objects.filter(event__in=selected_registrations.values('event'), status=Attendance.STATUS_ATTENDED).count()
    if selected_event:
        attended = Attendance.objects.filter(event=selected_event, status=Attendance.STATUS_ATTENDED).count()
    absent = Attendance.objects.filter(
        event__in=selected_registrations.values('event'),
        status=Attendance.STATUS_ABSENT,
    ).count() if not selected_event else Attendance.objects.filter(event=selected_event, status=Attendance.STATUS_ABSENT).count()
    attendance_rate = round((attended / total_registered * 100), 1) if total_registered else 0

    page_number = request.GET.get('page', 1)
    page = Paginator(registrations, 25).get_page(page_number)

    return render(request, 'admin/attendance.html', {
        'page': page,
        'events': Event.objects.order_by('-start_date', 'title'),
        'selected_event_id': event_id,
        'selected_rsvp_status': rsvp_status,
        'selected_attendance_status': attendance_status,
        'query': query,
        'total_registered': total_registered,
        'total_attended': attended,
        'total_absent': absent,
        'attendance_rate': attendance_rate,
    })


def export_attendance_csv(registrations):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="pydata-kampala-attendance.csv"'
    writer = csv.writer(response)
    writer.writerow(('Full Name', 'Email', 'Event', 'RSVP Status', 'Attendance Status', 'Checked-in At'))
    for rsvp in registrations.select_related('event').prefetch_related('attendance'):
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


def website_form(request, slug):
    form_definition = get_object_or_404(WebsiteForm, slug=slug, is_published=True)
    submitted = False

    if request.method == 'POST':
        data = {}
        valid = True
        for field in form_definition.fields.all():
            value = request.POST.get(field.label, '')
            if field.required and not value:
                valid = False
                break
            data[field.label] = value
            if field.field_type == 'select' and value and value not in field.choices.splitlines():
                valid = False
                break
        if valid:
            FormSubmission.objects.create(form=form_definition, data=data)
            submitted = True
        else:
            messages.error(request, 'Please complete all required fields.')

    return render(request, 'website_form.html', {
        'website_form': form_definition,
        'form_fields': form_definition.fields.all(),
        'submitted': submitted,
    })


def admin_search(request):
    query = request.GET.get('q', '').strip()
    can_manage_events = user_has_any_portal_role(request.user, EVENTS_MANAGER_ROLE)
    is_site_admin = request.user.is_superuser
    events = Event.objects.none()
    pages = Page.objects.none()
    rsvps = RSVP.objects.none()
    users = get_user_model().objects.none()

    if query:
        event_queryset = Event.objects.all() if can_manage_events else Event.objects.filter(is_published=True)
        events = event_queryset.filter(
            Q(title__icontains=query) | Q(location__icontains=query) | Q(summary__icontains=query)
        ).order_by('-start_date')[:20]
        if is_site_admin:
            pages = Page.objects.filter(
                Q(title__icontains=query) | Q(slug__icontains=query) | Q(heading__icontains=query)
            ).order_by('title')[:20]
            users = get_user_model().objects.filter(
                Q(username__icontains=query) | Q(first_name__icontains=query) |
                Q(last_name__icontains=query) | Q(email__icontains=query)
            ).order_by('username')[:20]
        if can_manage_events:
            rsvps = RSVP.objects.filter(
                Q(full_name__icontains=query) | Q(email__icontains=query) | Q(organization__icontains=query)
            ).select_related('event').order_by('-created_at')[:20]

    return render(request, 'admin/search.html', {
        'query': query,
        'events': events,
        'pages': pages,
        'rsvps': rsvps,
        'users': users,
        'can_manage_events': can_manage_events,
        'is_site_admin': is_site_admin,
    })
