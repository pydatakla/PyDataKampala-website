from django.contrib import admin
import csv
from django.http import HttpResponse
from django.contrib.auth.models import User
from .models import Attendance, Event, Page, PageSection, RSVP


class PageSectionInline(admin.TabularInline):
    model = PageSection
    extra = 1
    fields = ('title', 'description', 'position')


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ('title', 'slug', 'show_in_navigation', 'navigation_order', 'is_published')
    list_filter = ('is_published', 'show_in_navigation')
    search_fields = ('title', 'slug', 'heading')
    prepopulated_fields = {'slug': ('title',)}
    inlines = (PageSectionInline,)
    fieldsets = (
        ('Page', {'fields': ('title', 'slug', 'is_published')}),
        ('Hero', {'fields': ('eyebrow', 'heading', 'intro')}),
        ('Sections', {'fields': ('section_label', 'section_heading')}),
        ('Callout', {'fields': ('callout_heading', 'action_label', 'action_route')}),
        ('Navigation', {'fields': ('navigation_label', 'navigation_order', 'show_in_navigation', 'navigation_cta')}),
    )


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'start_date', 'start_time', 'location', 'is_published')
    list_filter = ('is_published', 'start_date')
    search_fields = ('title', 'location')
    prepopulated_fields = {'slug': ('title',)}
    date_hierarchy = 'start_date'
    fields = (
        'title', 'slug', 'category', 'summary', 'description',
        'start_date', 'start_time', 'end_date', 'end_time',
        'location', 'poster', 'is_published',
    )


@admin.register(RSVP)
class RSVPAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'email', 'event', 'status', 'created_at')
    search_fields = ('full_name', 'email', 'organization')
    list_select_related = ('event',)
    list_per_page = 25

    actions = ('export_rsvps_csv',)

    def export_rsvps_csv(self, request, queryset):
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="pydata-kampala-rsvps.csv"'
        writer = csv.writer(response)
        writer.writerow(('Name', 'Email', 'Organization', 'Event', 'Status', 'Registered at'))
        for rsvp in queryset.select_related('event'):
            writer.writerow((
                rsvp.full_name,
                rsvp.email,
                rsvp.organization,
                rsvp.event.title,
                rsvp.status,
                rsvp.created_at.isoformat(),
            ))
        return response

    export_rsvps_csv.short_description = 'Export selected RSVPs to CSV'

    def changelist_view(self, request, extra_context=None):
        page_size = request.GET.get('page_size')
        if page_size in ('10', '25', '50', '100'):
            self.list_per_page = int(page_size)
        if request.GET.get('export') == 'csv':
            queryset = self.get_queryset(request)
            response = self.export_rsvps_csv(request, queryset)
            if response:
                return response
        return super().changelist_view(request, extra_context=extra_context)


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('rsvp', 'event', 'status', 'checked_in_at', 'recorded_by', 'updated_at')
    list_filter = ('status', 'event')
    search_fields = ('rsvp__full_name', 'rsvp__email', 'event__title')
    list_select_related = ('rsvp', 'event', 'recorded_by')
