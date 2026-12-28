from django import forms
from django.core.exceptions import ValidationError
from django.contrib.auth.models import Group
from urllib.parse import urlsplit
from website.models import Event, SiteConfiguration, Sponsor
from .roles import COMMUNITY_VOLUNTEER_ROLE, EVENTS_MANAGER_ROLE


class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    widget = MultipleImageInput

    def clean(self, data, initial=None):
        if not data:
            return []
        files = data if isinstance(data, (list, tuple)) else [data]
        return [super(MultipleImageField, self).clean(upload, initial) for upload in files]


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
    youtube_recording_url = forms.URLField(
        required=False,
        max_length=500,
        label='YouTube recording link',
        help_text='Optional; use a YouTube video URL for the post-event recap.',
    )
    gallery_images = MultipleImageField(
        required=False,
        label='Add gallery photos',
        help_text='Upload one or more photos. Gallery photos are shown publicly for physical events.',
        widget=MultipleImageInput(attrs={'accept': 'image/*'}),
    )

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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(list(self.Meta.fields) + ['gallery_images'])

    def clean_ticket_type(self):
        return self.cleaned_data.get('ticket_type') or Event.TICKET_TYPE_FREE

    def clean_event_type(self):
        return self.cleaned_data.get('event_type') or Event.EVENT_TYPE_PHYSICAL

    def clean_youtube_recording_url(self):
        url = self.cleaned_data.get('youtube_recording_url', '')
        if url and urlsplit(url).hostname not in {
            'youtube.com',
            'www.youtube.com',
            'm.youtube.com',
            'youtu.be',
            'www.youtu.be',
        }:
            raise ValidationError('Enter a YouTube video link.')
        return url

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
            'location', 'map_url', 'online_meeting_url', 'youtube_recording_url',
            'poster', 'is_published', 'show_on_homepage', 'ticket_type',
            'sponsors', 'call_for_proposals', 'proposal_url', 'proposal_deadline', 'proposal_description',
        )
        widgets = {
            'summary': forms.Textarea(attrs={'rows': 3}),
            'description': forms.Textarea(attrs={'rows': 6}),
            'sponsors': forms.SelectMultiple,
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
        }


class SponsorManagementForm(forms.ModelForm):
    category = forms.ChoiceField(
        choices=(
            ('event', 'Event sponsor'),
            ('community', 'Community sponsor'),
        ),
        help_text='Choose whether this is an event or community sponsor. Active sponsors appear on the homepage automatically.',
    )
    publish_locations = forms.MultipleChoiceField(
        choices=(
            ('community', 'Community page'),
        ),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'checkbox-select-multiple'}),
        label='Also publish on',
        help_text='Homepage display is automatic for active sponsors.',
    )

    class Meta:
        model = Sponsor
        fields = (
            'name',
            'logo',
            'website_url',
            'sponsorship_type',
            'package_tier',
            'is_active',
            'display_order',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['sponsorship_type'].help_text = (
            'Choose the main way this organization supports PyData Kampala.'
        )
        self.fields['package_tier'].help_text = (
            'Set this for Diamond, Platinum, Gold, or Silver conference packages.'
        )
        if self.instance and self.instance.pk:
            self.initial['category'] = (
                'community' if self.instance.is_community_sponsor else 'event'
            )
            self.initial['publish_locations'] = (
                ['community'] if self.instance.show_on_community_page else []
            )
        self.order_fields((
            'name',
            'logo',
            'website_url',
            'category',
            'sponsorship_type',
            'package_tier',
            'is_active',
            'publish_locations',
            'display_order',
        ))

    def clean(self):
        cleaned_data = super().clean()
        if (
            cleaned_data.get('package_tier')
            and cleaned_data.get('sponsorship_type') != Sponsor.TYPE_CONFERENCE
        ):
            self.add_error(
                'package_tier',
                'Package tiers are only available for conference sponsorships.',
            )
        return cleaned_data

    def save(self, commit=True):
        sponsor = super().save(commit=False)
        sponsor.is_community_sponsor = self.cleaned_data['category'] == 'community'
        locations = self.cleaned_data['publish_locations']
        sponsor.show_on_homepage = sponsor.is_active
        sponsor.show_on_community_page = 'community' in locations
        if commit:
            sponsor.save()
        return sponsor


class SiteConfigurationForm(forms.ModelForm):
    class Meta:
        model = SiteConfiguration
        fields = ('contact_email', 'contact_phone', 'contact_address', 'logo')
        labels = {
            'contact_email': 'Public contact email',
            'contact_phone': 'Contact phone',
            'contact_address': 'Contact address',
            'logo': 'Website logo',
        }
        help_texts = {
            'contact_email': 'Used for public contact links, including sponsorship inquiries.',
            'logo': 'Upload an image to replace the PyData Kampala wordmark in the public site header.',
        }
        widgets = {
            'contact_address': forms.TextInput(attrs={'autocomplete': 'street-address'}),
            'contact_phone': forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel'}),
            'logo': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
        }
