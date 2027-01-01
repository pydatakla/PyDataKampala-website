from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.text import slugify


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
    builder_layout = models.JSONField(default=list, blank=True)
    code_mode = models.BooleanField(default=False)
    custom_html = models.TextField(blank=True)
    custom_css = models.TextField(blank=True)
    theme_primary = models.CharField(max_length=7, default='#1677b9')
    theme_accent = models.CharField(max_length=7, default='#f59e0b')
    theme_background = models.CharField(max_length=7, default='#ffffff')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('navigation_order', 'title')

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('website-page', args=[self.slug])

    def save(self, *args, **kwargs):
        max_length = self._meta.get_field('slug').max_length
        base_slug = (slugify(self.slug or self.title)[:max_length].rstrip('-') or 'page')
        slug = base_slug
        suffix = 2
        while Page.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            suffix_text = f'-{suffix}'
            slug = f'{base_slug[:max_length - len(suffix_text)].rstrip("-")}{suffix_text}'
            suffix += 1
        self.slug = slug
        if not self.action_route:
            self.action_route = 'join'
        super().save(*args, **kwargs)


class PageSection(models.Model):
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name='sections')
    title = models.CharField(max_length=160)
    description = models.TextField()
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('position', 'id')

    def __str__(self):
        return self.title


class WebsiteForm(models.Model):
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    description = models.TextField(blank=True)
    submit_label = models.CharField(max_length=80, default='Submit')
    success_message = models.CharField(max_length=240, default='Thank you. Your response has been submitted.')
    is_published = models.BooleanField(default=False)
    code_mode = models.BooleanField(default=False)
    custom_html = models.TextField(blank=True)
    custom_css = models.TextField(blank=True)
    builder_layout = models.JSONField(default=list, blank=True)
    theme_primary = models.CharField(max_length=7, default='#1677b9')
    theme_accent = models.CharField(max_length=7, default='#f59e0b')
    theme_background = models.CharField(max_length=7, default='#ffffff')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('title',)

    def __str__(self):
        return self.title


class WebsiteFormField(models.Model):
    FIELD_TYPE_CHOICES = (
        ('text', 'Text'),
        ('email', 'Email'),
        ('phone', 'Phone'),
        ('number', 'Number'),
        ('textarea', 'Text area'),
        ('select', 'Dropdown'),
        ('checkbox', 'Checkbox'),
    )

    form = models.ForeignKey(WebsiteForm, on_delete=models.CASCADE, related_name='fields')
    label = models.CharField(max_length=160)
    field_type = models.CharField(max_length=20, choices=FIELD_TYPE_CHOICES, default='text')
    placeholder = models.CharField(max_length=160, blank=True)
    choices = models.TextField(blank=True, help_text='One option per line for dropdown fields.')
    required = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('position', 'id')

    def __str__(self):
        return self.label


class FormSubmission(models.Model):
    form = models.ForeignKey(WebsiteForm, on_delete=models.CASCADE, related_name='submissions')
    data = models.JSONField(default=dict)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-submitted_at',)


class GmailAccountConnection(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    email = models.EmailField()
    encrypted_refresh_token = models.TextField()
    connected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='+',
    )
    connected_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.email


class GmailOAuthClientConfiguration(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    encrypted_credentials = models.TextField()
    configured_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='+',
    )
    configured_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return 'Gmail OAuth client configuration'


class MeetupAccountConnection(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    encrypted_token_data = models.TextField()
    connected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='+',
    )
    connected_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return 'Meetup account connection'


class SiteConfiguration(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    contact_email = models.EmailField(default='hello@pydatakampala.org')
    contact_phone = models.CharField(max_length=40, blank=True)
    contact_address = models.CharField(max_length=240, blank=True)
    logo = models.ImageField(upload_to='site-branding/', blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return 'PyData Kampala site configuration'


class ProposalSubmission(models.Model):
    TYPE_CHOICES = (
        ('talk', 'Talk'),
        ('workshop', 'Workshop'),
        ('demo', 'Demo'),
        ('panel', 'Panel'),
        ('project', 'Community project'),
        ('other', 'Other'),
    )
    STATUS_SUBMITTED = 'submitted'
    STATUS_UNDER_REVIEW = 'under_review'
    STATUS_ACCEPTED = 'accepted'
    STATUS_WAITLISTED = 'waitlisted'
    STATUS_DECLINED = 'declined'
    STATUS_CHOICES = (
        (STATUS_SUBMITTED, 'Submitted'),
        (STATUS_UNDER_REVIEW, 'Under review'),
        (STATUS_ACCEPTED, 'Accepted'),
        (STATUS_WAITLISTED, 'Waitlisted'),
        (STATUS_DECLINED, 'Declined'),
    )

    event = models.ForeignKey(
        'Event',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='proposal_submissions',
    )
    full_name = models.CharField(max_length=160)
    email = models.EmailField()
    organization = models.CharField(max_length=160, blank=True)
    proposal_title = models.CharField(max_length=200)
    proposal_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='talk')
    abstract = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SUBMITTED)
    reviewer_notes = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='reviewed_proposals',
    )
    reviewed_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)

    def __str__(self):
        return f'{self.proposal_title} - {self.full_name}'


class VolunteerSubmission(models.Model):
    STATUS_NEW = 'new'
    STATUS_CONTACTED = 'contacted'
    STATUS_ACCEPTED = 'accepted'
    STATUS_DECLINED = 'declined'
    STATUS_CHOICES = (
        (STATUS_NEW, 'New'),
        (STATUS_CONTACTED, 'Contacted'),
        (STATUS_ACCEPTED, 'Accepted'),
        (STATUS_DECLINED, 'Declined'),
    )

    full_name = models.CharField(max_length=160)
    email = models.EmailField()
    phone = models.CharField(max_length=40, blank=True)
    organization = models.CharField(max_length=160, blank=True)
    interests = models.CharField(max_length=240)
    skills = models.TextField()
    availability = models.CharField(max_length=160)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_NEW)
    assigned_event = models.ForeignKey(
        'Event',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='volunteer_submissions',
    )
    portal_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='volunteer_submissions',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)

    def __str__(self):
        return f'{self.full_name} - {self.interests}'


class Sponsor(models.Model):
    TYPE_CONFERENCE = 'conference'
    TYPE_DIVERSITY = 'diversity'
    TYPE_MEETUP_IN_KIND = 'meetup_in_kind'
    TYPE_COMMUNITY_PARTNER = 'community_partner'
    TYPE_CHOICES = (
        (TYPE_CONFERENCE, 'Conference sponsorship package'),
        (TYPE_DIVERSITY, 'Diversity & Scholarship Sponsor'),
        (TYPE_MEETUP_IN_KIND, 'Local Meetup Host & In-Kind Sponsor'),
        (TYPE_COMMUNITY_PARTNER, 'Community Partner'),
    )
    TIER_DIAMOND = 'diamond'
    TIER_PLATINUM = 'platinum'
    TIER_GOLD = 'gold'
    TIER_SILVER = 'silver'
    TIER_CHOICES = (
        (TIER_DIAMOND, 'Diamond'),
        (TIER_PLATINUM, 'Platinum'),
        (TIER_GOLD, 'Gold'),
        (TIER_SILVER, 'Silver'),
    )

    name = models.CharField(max_length=160, unique=True)
    logo = models.ImageField(upload_to='sponsor-logos/', blank=True)
    website_url = models.URLField(max_length=500, blank=True)
    sponsorship_type = models.CharField(
        max_length=24,
        choices=TYPE_CHOICES,
        default=TYPE_CONFERENCE,
    )
    package_tier = models.CharField(max_length=20, choices=TIER_CHOICES, blank=True)
    is_community_sponsor = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    show_on_homepage = models.BooleanField(default=False)
    show_on_community_page = models.BooleanField(default=False)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('display_order', 'name')

    def __str__(self):
        return self.name


class Event(models.Model):
    CATEGORY_MEETUP = 'meetup'
    CATEGORY_CONFERENCE = 'conference'
    CATEGORY_WEEKLY_HANGOUT = 'weekly_hangout'
    CATEGORY_R_COMMUNITY = 'r_community'
    CATEGORY_OPEN_SOURCE = 'open_source'
    CATEGORY_CHOICES = (
        (CATEGORY_MEETUP, 'Meetups'),
        (CATEGORY_CONFERENCE, 'Conference'),
        (CATEGORY_WEEKLY_HANGOUT, 'Weekly Hangouts'),
        (CATEGORY_R_COMMUNITY, 'R Community'),
        (CATEGORY_OPEN_SOURCE, 'Open Source'),
    )
    EVENT_TYPE_PHYSICAL = 'physical'
    EVENT_TYPE_ONLINE = 'online'
    EVENT_TYPE_HYBRID = 'hybrid'
    EVENT_TYPE_CHOICES = (
        (EVENT_TYPE_PHYSICAL, 'Physical'),
        (EVENT_TYPE_ONLINE, 'Online'),
        (EVENT_TYPE_HYBRID, 'Hybrid'),
    )

    TICKET_TYPE_FREE = 'free'
    TICKET_TYPE_PAID = 'paid'
    TICKET_TYPE_CHOICES = (
        (TICKET_TYPE_FREE, 'Free'),
        (TICKET_TYPE_PAID, 'Paid'),
    )

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, blank=True, unique=True)
    category = models.CharField(
        max_length=80,
        choices=CATEGORY_CHOICES,
        default=CATEGORY_WEEKLY_HANGOUT,
    )
    event_type = models.CharField(
        max_length=10,
        choices=EVENT_TYPE_CHOICES,
        default=EVENT_TYPE_PHYSICAL,
    )
    topics = models.CharField(max_length=250, blank=True)
    summary = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    speaker_name = models.CharField(max_length=160, blank=True)
    speaker_title = models.CharField(max_length=160, blank=True)
    speaker_bio = models.TextField(blank=True)
    speaker_photo = models.ImageField(upload_to='event-speakers/', blank=True)
    start_date = models.DateField()
    start_time = models.TimeField(blank=True, null=True)
    end_date = models.DateField(blank=True, null=True)
    end_time = models.TimeField(blank=True, null=True)
    location = models.CharField(max_length=200, blank=True)
    map_url = models.URLField(max_length=500, blank=True)
    online_meeting_url = models.URLField(max_length=500, blank=True)
    post_event_recap = models.TextField(blank=True)
    youtube_recording_url = models.URLField(max_length=500, blank=True)
    image_path = models.CharField(max_length=255, blank=True, default='images/community-learn.jpg')
    poster = models.ImageField(upload_to='event-posters/', blank=True)
    sponsors = models.ManyToManyField(Sponsor, blank=True, related_name='events')
    is_published = models.BooleanField(default=False)
    show_on_homepage = models.BooleanField(default=False)
    ticket_type = models.CharField(max_length=10, choices=TICKET_TYPE_CHOICES, default=TICKET_TYPE_FREE)
    call_for_proposals = models.BooleanField(default=False)
    proposal_url = models.URLField(max_length=500, blank=True)
    proposal_deadline = models.DateField(blank=True, null=True)
    proposal_description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('start_date', 'start_time', 'title')

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('event-detail', args=[self.slug])

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title)
            slug = base_slug
            suffix = 2
            while Event.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base_slug}-{suffix}'
                suffix += 1
            self.slug = slug
        super().save(*args, **kwargs)
        if self.show_on_homepage:
            Event.objects.filter(show_on_homepage=True).exclude(pk=self.pk).update(show_on_homepage=False)


class EventGalleryImage(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='gallery_images')
    image = models.ImageField(upload_to='event-galleries/')
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('display_order', 'id')

    def __str__(self):
        return f'{self.event.title} gallery photo {self.display_order + 1}'


class TicketPackage(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='ticket_packages')
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(max_length=10, default='UGX')
    quantity_available = models.PositiveIntegerField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('position', 'id')

    def __str__(self):
        return f'{self.name} - {self.event.title}'


class RSVP(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='rsvps')
    ticket_package = models.ForeignKey(
        TicketPackage,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='rsvps',
    )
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
