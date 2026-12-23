from django import template
from django.contrib.auth import get_user_model
from django.contrib.admin.models import LogEntry
from django.utils import timezone
from django.db.models import Count
from ..models import Event, Page, RSVP

register = template.Library()


@register.simple_tag
def admin_portal_stats():
    today = timezone.localdate()
    recent_rsvps = RSVP.objects.select_related('event').order_by('-created_at')[:5]
    upcoming_events = Event.objects.filter(is_published=True, start_date__gte=today).order_by('start_date')[:5]
    rsvp_statuses = RSVP.objects.values('status').annotate(total=Count('id')).order_by('status')

    return {
        'accounts': get_user_model().objects.count(),
        'staff': get_user_model().objects.filter(is_staff=True).count(),
        'pages': Page.objects.count(),
        'published_pages': Page.objects.filter(is_published=True).count(),
        'events': Event.objects.count(),
        'upcoming_events': Event.objects.filter(is_published=True, start_date__gte=today).count(),
        'rsvps': RSVP.objects.count(),
        'registered_rsvps': RSVP.objects.filter(status='registered').count(),
        'attended_rsvps': RSVP.objects.filter(status='attended').count(),
        'cancelled_rsvps': RSVP.objects.filter(status='cancelled').count(),
        'recent_rsvps': recent_rsvps,
        'upcoming_event_list': upcoming_events,
        'rsvp_statuses': rsvp_statuses,
    }


@register.simple_tag
def recent_admin_actions(limit=8):
    return LogEntry.objects.select_related('user', 'content_type').order_by('-action_time')[:limit]
