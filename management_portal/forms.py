from django import forms
from website.models import Event


class EventManagementForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = (
            'title', 'slug', 'category', 'summary', 'description',
            'start_date', 'start_time', 'end_date', 'end_time',
            'location', 'poster', 'is_published',
        )
        widgets = {
            'summary': forms.Textarea(attrs={'rows': 3}),
            'description': forms.Textarea(attrs={'rows': 6}),
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
        }
