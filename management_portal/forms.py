from django import forms
from django.contrib.auth.models import Group
from website.models import Event
from .roles import COMMUNITY_VOLUNTEER_ROLE, EVENTS_MANAGER_ROLE


class VolunteerOnboardingForm(forms.Form):
    role = forms.ModelChoiceField(
        queryset=Group.objects.none(),
        label='Portal role',
    )
    event = forms.ModelChoiceField(
        queryset=Event.objects.none(),
        label='Assign to event',
        required=False,
        empty_label='No event assignment',
    )

    def __init__(self, *args, allowed_roles=None, **kwargs):
        super().__init__(*args, **kwargs)
        role_names = allowed_roles or (COMMUNITY_VOLUNTEER_ROLE, EVENTS_MANAGER_ROLE)
        self.fields['role'].queryset = Group.objects.filter(name__in=role_names).order_by('name')
        self.fields['event'].queryset = Event.objects.order_by('-start_date', 'title')


class EventManagementForm(forms.ModelForm):
    event_type = forms.ChoiceField(
        choices=Event.EVENT_TYPE_CHOICES,
        required=False,
        initial=Event.EVENT_TYPE_PHYSICAL,
    )

    ticket_type = forms.ChoiceField(
        choices=Event.TICKET_TYPE_CHOICES,
        required=False,
        initial=Event.TICKET_TYPE_FREE,
    )

    def clean_ticket_type(self):
        return self.cleaned_data.get('ticket_type') or Event.TICKET_TYPE_FREE

    def clean_event_type(self):
        return self.cleaned_data.get('event_type') or Event.EVENT_TYPE_PHYSICAL

    def clean(self):
        cleaned_data = super().clean()
        event_type = cleaned_data.get('event_type') or Event.EVENT_TYPE_PHYSICAL
        if event_type in (Event.EVENT_TYPE_ONLINE, Event.EVENT_TYPE_HYBRID) and not cleaned_data.get('online_meeting_url'):
            self.add_error('online_meeting_url', 'Add the online meeting link for online or hybrid events.')
        return cleaned_data

    class Meta:
        model = Event
        fields = (
            'title', 'category', 'event_type', 'summary', 'description',
            'start_date', 'start_time', 'end_date', 'end_time',
            'location', 'map_url', 'online_meeting_url', 'poster', 'is_published', 'show_on_homepage', 'ticket_type',
            'call_for_proposals', 'proposal_url', 'proposal_deadline', 'proposal_description',
        )
        widgets = {
            'summary': forms.Textarea(attrs={'rows': 3}),
            'description': forms.Textarea(attrs={'rows': 6}),
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
        }
