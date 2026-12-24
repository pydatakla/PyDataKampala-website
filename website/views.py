import csv

from django.contrib.auth import get_user_model
from django.contrib import messages
from django.db.models import Q
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from .forms import RSVPForm
from .models import Attendance, Event, Page, RSVP


PAGE_CONTENT = {
    'about': {
        'title': 'About',
        'eyebrow': 'About PyData Kampala',
        'heading': 'A welcoming home for data and Python in Kampala.',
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
    return render(request, 'home.html')


def content_page(request, page_slug):
    return render(request, 'content_page.html', {'page': PAGE_CONTENT[page_slug]})


def events(request):
    today = timezone.localdate()
    upcoming_events = Event.objects.filter(
        is_published=True,
        start_date__gte=today,
    ).order_by('start_date', 'start_time', 'title')

    return render(request, 'calendar.html', {'events': upcoming_events})


def event_detail(request, slug):
    event = get_object_or_404(Event, slug=slug, is_published=True)
    form = RSVPForm(request.POST or None)
    ticket = request.session.pop('rsvp_ticket', None)

    if request.method == 'POST' and form.is_valid():
        rsvp = form.save(commit=False)
        rsvp.event = event
        rsvp.save()
        ticket_code = f"PDK-{rsvp.pk:05d}"
        email_sent = False
        email_subject = f"Your PyData Kampala ticket: {event.title}"
        time_line = f"Time: {event.start_time.strftime('%I:%M %p')}\n" if event.start_time else ""
        location_line = f"Location: {event.location}\n" if event.location else ""
        email_body = (
            f"You’re on the list, {rsvp.full_name}!\n\n"
            f"Event: {event.title}\n"
            f"Date: {event.start_date.strftime('%A, %d %B %Y')}\n"
            f"{time_line}"
            f"{location_line}"
            f"Ticket: {ticket_code}\n"
            "Please present this ticket at the event.\n"
        )
        try:
            email_sent = send_mail(
                email_subject,
                email_body,
                None,
                [rsvp.email],
                fail_silently=False,
            ) == 1
        except Exception:
            email_sent = False

        request.session['rsvp_ticket'] = {
            'code': ticket_code,
            'name': rsvp.full_name,
            'email': rsvp.email,
            'event_title': event.title,
            'date': event.start_date.strftime('%A, %d %B %Y'),
            'time': event.start_time.strftime('%I:%M %p') if event.start_time else '',
            'location': event.location,
            'email_sent': email_sent,
        }
        return redirect(f"{reverse('event-detail', args=[event.slug])}?registered=1")

    return render(request, 'event_rsvp.html', {'event': event, 'form': form, 'ticket': ticket})


def r_community(request):
    return render(request, 'r_community.html')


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


def admin_search(request):
    query = request.GET.get('q', '').strip()
    events = Event.objects.none()
    pages = Page.objects.none()
    rsvps = RSVP.objects.none()
    users = get_user_model().objects.none()

    if query:
        events = Event.objects.filter(
            Q(title__icontains=query) | Q(location__icontains=query) | Q(summary__icontains=query)
        ).order_by('-start_date')[:20]
        pages = Page.objects.filter(
            Q(title__icontains=query) | Q(slug__icontains=query) | Q(heading__icontains=query)
        ).order_by('title')[:20]
        rsvps = RSVP.objects.filter(
            Q(full_name__icontains=query) | Q(email__icontains=query) | Q(organization__icontains=query)
        ).select_related('event').order_by('-created_at')[:20]
        users = get_user_model().objects.filter(
            Q(username__icontains=query) | Q(first_name__icontains=query) |
            Q(last_name__icontains=query) | Q(email__icontains=query)
        ).order_by('username')[:20]

    return render(request, 'admin/search.html', {
        'query': query,
        'events': events,
        'pages': pages,
        'rsvps': rsvps,
        'users': users,
    })
