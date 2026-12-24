import csv

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from website.models import Attendance, Event, RSVP
from .forms import EventManagementForm


@staff_member_required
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
        start_date__gte=today,
    ).annotate(rsvp_count=Count('rsvps'))
    upcoming_events = upcoming_events.order_by(sort_field, 'title')
    page_size = request.GET.get('page_size', '10')
    if page_size not in ('10', '25', '50', '100'):
        page_size = '10'
    upcoming_page = Paginator(upcoming_events, int(page_size)).get_page(request.GET.get('page', 1))
    return render(request, 'management/dashboard.html', {
        'event_count': Event.objects.count(),
        'upcoming_count': Event.objects.filter(is_published=True, start_date__gte=today).count(),
        'rsvp_count': RSVP.objects.count(),
        'attended_count': Attendance.objects.filter(status=Attendance.STATUS_ATTENDED).count(),
        'upcoming_events': upcoming_page,
        'sort': sort,
        'page_size': page_size,
    })


@staff_member_required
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
    event_list = Event.objects.all()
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
    })


@staff_member_required
def event_create(request):
    form = EventManagementForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Event created successfully.')
        return redirect('management_portal:events')
    return render(request, 'management/event_form.html', {'form': form, 'mode': 'Create'})


@staff_member_required
def event_edit(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    form = EventManagementForm(request.POST or None, request.FILES or None, instance=event)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Event updated successfully.')
        return redirect('management_portal:events')
    return render(request, 'management/event_form.html', {'form': form, 'mode': 'Edit', 'event': event})


@staff_member_required
def attendance(request):
    event_id = request.GET.get('event')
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
            for rsvp in RSVP.objects.filter(pk__in=rsvp_ids).select_related('event'):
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
