from django import forms
from .models import ProposalSubmission, RSVP, VolunteerSubmission


class RSVPForm(forms.ModelForm):
    class Meta:
        model = RSVP
        fields = ('full_name', 'email', 'organization', 'message')
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'you@example.com'}),
            'organization': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Organization (optional)'}),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Anything you would like to share'}),
        }


class TicketCheckoutForm(forms.Form):
    full_name = forms.CharField(
        max_length=160,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your name'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'you@example.com'}),
    )
    organization = forms.CharField(
        max_length=160,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Organization (optional)'}),
    )
    message = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Anything you would like to share'}),
    )


class ProposalSubmissionForm(forms.ModelForm):
    class Meta:
        model = ProposalSubmission
        fields = (
            'event', 'full_name', 'email', 'organization',
            'proposal_title', 'proposal_type', 'abstract',
        )
        widgets = {
            'event': forms.Select(attrs={'class': 'form-control'}),
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'you@example.com'}),
            'organization': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Organization (optional)'}),
            'proposal_title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Proposal title'}),
            'proposal_type': forms.Select(attrs={'class': 'form-control'}),
            'abstract': forms.Textarea(attrs={'class': 'form-control', 'rows': 6, 'placeholder': 'Describe your talk, workshop, demo, or project'}),
        }


class VolunteerSubmissionForm(forms.ModelForm):
    class Meta:
        model = VolunteerSubmission
        fields = (
            'full_name', 'email', 'phone', 'organization',
            'interests', 'skills', 'availability', 'message',
        )
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'you@example.com'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Phone number (optional)'}),
            'organization': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Organization (optional)'}),
            'interests': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Events, community, design, outreach, technology...'}),
            'skills': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Tell us what you can contribute'}),
            'availability': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Weekends, evenings, monthly...'}),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Anything else you would like us to know'}),
        }