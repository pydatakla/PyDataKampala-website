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
    poster = models.ImageField(upload_to='event-posters/', blank=True)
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


class Attendance(models.Model):
    STATUS_ATTENDED = 'attended'
    STATUS_ABSENT = 'absent'
    STATUS_NOT_CHECKED_IN = 'not_checked_in'
    STATUS_CHOICES = (
        (STATUS_ATTENDED, 'Attended'),
        (STATUS_ABSENT, 'Absent'),
        (STATUS_NOT_CHECKED_IN, 'Not checked in'),
    )

    rsvp = models.OneToOneField(RSVP, on_delete=models.CASCADE, related_name='attendance')
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='attendance_records')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_NOT_CHECKED_IN)
    checked_in_at = models.DateTimeField(blank=True, null=True)
    recorded_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='recorded_attendance',
    )
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('rsvp__full_name',)
        verbose_name = 'Attendance'
        verbose_name_plural = 'Attendance records'
        constraints = (
            models.UniqueConstraint(fields=('rsvp', 'event'), name='unique_rsvp_event_attendance'),
        )

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.rsvp_id and self.event_id and self.rsvp.event_id != self.event_id:
            raise ValidationError('The attendance event must match the RSVP event.')

    def save(self, *args, **kwargs):
        if self.rsvp_id:
            self.event = self.rsvp.event
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.rsvp.full_name} - {self.get_status_display()}'
