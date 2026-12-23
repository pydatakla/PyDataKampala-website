from django.db import models
from django.urls import reverse


class Page(models.Model):
    title = models.CharField(max_length=150)
    slug = models.SlugField(max_length=80, unique=True)
    eyebrow = models.CharField(max_length=120, blank=True)
    heading = models.CharField(max_length=240)
    intro = models.TextField()
    section_label = models.CharField(max_length=120, blank=True)
    section_heading = models.CharField(max_length=240, blank=True)
    callout_heading = models.CharField(max_length=240, blank=True)
    action_label = models.CharField(max_length=100, blank=True)
    action_route = models.CharField(max_length=40, default='join')
    navigation_label = models.CharField(max_length=80, blank=True)
    navigation_order = models.PositiveSmallIntegerField(default=100)
    show_in_navigation = models.BooleanField(default=False)
    navigation_cta = models.BooleanField(default=False)
    is_published = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('navigation_order', 'title')

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('content-page', args=[self.slug])


class PageSection(models.Model):
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name='sections')
    title = models.CharField(max_length=160)
    description = models.TextField()
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('position', 'id')

    def __str__(self):
        return self.title


class Event(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, blank=True, unique=True)
    category = models.CharField(max_length=80, default='DATA SCIENCE HANGOUT')
    summary = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    start_date = models.DateField()
    start_time = models.TimeField(blank=True, null=True)
    end_date = models.DateField(blank=True, null=True)
    end_time = models.TimeField(blank=True, null=True)
    location = models.CharField(max_length=200, blank=True)
    image_path = models.CharField(max_length=255, blank=True, default='images/community-learn.jpg')
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('start_date', 'start_time', 'title')

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('event-detail', args=[self.slug])


class RSVP(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='rsvps')
    full_name = models.CharField(max_length=160)
    email = models.EmailField()
    organization = models.CharField(max_length=160, blank=True)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=12, default='registered', choices=[
        ('registered', 'Registered'),
        ('attended', 'Attended'),
        ('cancelled', 'Cancelled'),
    ])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)
        verbose_name = 'RSVP'
        verbose_name_plural = 'RSVPs'

    def __str__(self):
        return f'{self.full_name} - {self.event.title}'
