from io import BytesIO
import base64
import json
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMessage
from django.test import override_settings
from datetime import timedelta

from .email_backend import GmailAPIEmailBackend, decrypt_refresh_token, decrypt_secret, encrypt_refresh_token, encrypt_secret
from .models import Attendance, Event, EventGalleryImage, FormSubmission, GmailAccountConnection, GmailOAuthClientConfiguration, MeetupAccountConnection, Page, ProposalSubmission, RSVP, SiteConfiguration, Sponsor, TicketPackage, VolunteerSubmission, WebsiteForm, WebsiteFormField


class EnvironmentAliasTests(SimpleTestCase):
    def test_project_vercel_hostname_is_allowed(self):
        from django.conf import settings

        self.assertIn('pydatakampala-website.vercel.app', settings.ALLOWED_HOSTS)

    def test_asset_environment_aliases_prefer_nonempty_values(self):
        from core.settings import _environment_value

        with patch.dict('os.environ', {
            'ASSETS_DATABASE_URL': ' postgresql://assets/db ',
            'DATABASE_URL': 'postgresql://standard/db',
        }):
            self.assertEqual(
                _environment_value('ASSETS_DATABASE_URL', 'DATABASE_URL'),
                'postgresql://assets/db',
            )

        with patch.dict('os.environ', {
            'ASSETS_DATABASE_URL': ' ',
            'DATABASE_URL': ' postgresql://standard/db ',
        }):
            self.assertEqual(
                _environment_value('ASSETS_DATABASE_URL', 'DATABASE_URL'),
                'postgresql://standard/db',
            )


class EventsPageTests(TestCase):
    def test_favicon_route_redirects_to_existing_site_icon(self):
        response = self.client.get('/favicon.ico')

        self.assertEqual(response.status_code, 301)
        self.assertEqual(response['Location'], '/static/images/pydata.png')

    def test_resources_page_redirects_to_pydata_org(self):
        response = self.client.get(reverse('resources'))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], 'https://pydata.org/')

    def test_call_for_proposals_page_calendar_and_submission(self):
        event = Event.objects.create(
            title='Proposal calendar event',
            slug='proposal-calendar-event',
            summary='A proposal test.',
            start_date=timezone.localdate() + timedelta(days=30),
            proposal_deadline=timezone.localdate() + timedelta(days=10),
            call_for_proposals=True,
            is_published=True,
        )

        response = self.client.get(reverse('call-for-proposals'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, event.title)
        self.assertContains(response, 'Deadline')

        response = self.client.post(
            reverse('submit-proposal'),
            {
                'event': event.pk,
                'full_name': 'Proposal Speaker',
                'email': 'speaker@example.com',
                'organization': 'Community',
                'proposal_title': 'A practical Python talk',
                'proposal_type': 'talk',
                'abstract': 'A useful data science session.',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Proposal submitted')
        self.assertTrue(ProposalSubmission.objects.filter(event=event, full_name='Proposal Speaker').exists())

    def test_events_page_and_event_detail_include_call_for_proposals(self):
        event = Event.objects.create(
            title='Proposal test event',
            slug='proposal-test-event',
            summary='A community event.',
            start_date=timezone.localdate() + timedelta(days=7),
            is_published=True,
            call_for_proposals=True,
            proposal_url='https://example.com/proposals',
            proposal_deadline=timezone.localdate() + timedelta(days=5),
            proposal_description='Submit a practical community talk.',
        )

        events_response = self.client.get(reverse('events'))
        self.assertEqual(events_response.status_code, 200)
        self.assertContains(events_response, 'Call for proposals')

        detail_response = self.client.get(reverse('event-detail', args=[event.slug]))
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, 'Share a talk, workshop, or project idea')
        self.assertContains(detail_response, 'https://example.com/proposals')
        self.assertContains(detail_response, 'Submit a practical community talk.')

    def test_event_sponsors_are_shown_on_event_detail(self):
        event = Event.objects.create(
            title='Sponsored event',
            slug='sponsored-event',
            summary='A community event.',
            start_date=timezone.localdate() + timedelta(days=7),
            is_published=True,
        )
        sponsor = Sponsor.objects.create(name='Event Sponsor', website_url='https://sponsor.example.com')
        Sponsor.objects.create(name='Inactive Event Sponsor', is_active=False)
        event.sponsors.add(sponsor)
        event.sponsors.add(Sponsor.objects.get(name='Inactive Event Sponsor'))

        response = self.client.get(reverse('event-detail', args=[event.slug]))

        self.assertContains(response, 'Event sponsors')
        self.assertContains(response, 'Event Sponsor')
        self.assertContains(response, 'https://sponsor.example.com')
        self.assertNotContains(response, 'Inactive Event Sponsor')

    def test_conference_sponsorship_packages_only_show_on_conference_events(self):
        conference = Event.objects.create(
            title='PyData Conference',
            slug='pydata-conference',
            summary='A community conference.',
            category=Event.CATEGORY_CONFERENCE,
            start_date=timezone.localdate() + timedelta(days=14),
            is_published=True,
        )
        meetup = Event.objects.create(
            title='PyData Meetup',
            slug='pydata-meetup',
            summary='A community meetup.',
            category=Event.CATEGORY_WEEKLY_HANGOUT,
            start_date=timezone.localdate() + timedelta(days=14),
            is_published=True,
        )

        conference_response = self.client.get(reverse('event-detail', args=[conference.slug]))
        meetup_response = self.client.get(reverse('event-detail', args=[meetup.slug]))

        self.assertContains(conference_response, 'id="sponsorship-packages"')
        self.assertContains(conference_response, 'Sponsorship tiers')
        self.assertContains(conference_response, 'Diamond')
        self.assertNotContains(meetup_response, 'id="sponsorship-packages"')
        self.assertNotContains(meetup_response, 'Sponsorship tiers')

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_event_detail_highlights_cover_speaker_topics_and_booking(self):
        from PIL import Image
        from tempfile import TemporaryDirectory

        cover_buffer = BytesIO()
        Image.new('RGB', (4, 3), color='navy').save(cover_buffer, format='PNG')
        speaker_buffer = BytesIO()
        Image.new('RGB', (2, 2), color='gold').save(speaker_buffer, format='PNG')
        start_date = timezone.localdate() + timedelta(days=14)
        event = Event.objects.create(
            title='Data storytelling workshop',
            summary='Learn to make your findings clear.',
            description='Bring a laptop and a dataset.\n\nWe will build a short narrative.',
            category=Event.CATEGORY_WEEKLY_HANGOUT,
            event_type=Event.EVENT_TYPE_PHYSICAL,
            topics='Data visualization, Communication',
            start_date=start_date,
            end_date=start_date,
            start_time='10:00',
            end_time='12:00',
            location='Kampala Innovation Village',
            map_url='https://maps.example.com/event',
            speaker_name='Dr. Ada N. Data',
            speaker_title='Research Scientist',
            speaker_bio='She helps teams tell better stories with data.',
            is_published=True,
        )

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            event.poster = SimpleUploadedFile(
                'event-cover.png',
                cover_buffer.getvalue(),
                content_type='image/png',
            )
            event.speaker_photo = SimpleUploadedFile(
                'speaker.png',
                speaker_buffer.getvalue(),
                content_type='image/png',
            )
            event.save()
            response = self.client.get(reverse('event-detail', args=[event.slug]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Weekly Hangouts')
        self.assertContains(response, 'Reserve your spot')
        self.assertContains(response, 'id="event-rsvp"')
        self.assertContains(response, 'Kampala Innovation Village')
        self.assertContains(response, 'View map')
        self.assertContains(response, 'Data visualization')
        self.assertContains(response, 'Communication')
        self.assertContains(response, 'Featured speaker')
        self.assertContains(response, 'Dr. Ada N. Data')
        self.assertContains(response, 'Research Scientist')
        response_html = response.content.decode()
        self.assertLess(response_html.index('Featured speaker'), response_html.index('About this event'))
        self.assertContains(response, 'event-cover.png')
        self.assertContains(response, 'speaker.png')

    def test_past_physical_event_recap_shows_gallery_recording_and_events_link(self):
        from PIL import Image

        event = Event.objects.create(
            title='Past physical event recap',
            slug='past-physical-event-recap',
            summary='A recap of an in-person event.',
            start_date=timezone.localdate() - timedelta(days=3),
            end_date=timezone.localdate() - timedelta(days=2),
            event_type=Event.EVENT_TYPE_PHYSICAL,
            post_event_recap='We welcomed the community for a hands-on session.\n\nAttendees shared projects and ideas.',
            youtube_recording_url='https://youtu.be/recap123',
            is_published=True,
        )
        image_buffer = BytesIO()
        Image.new('RGB', (2, 2), color='blue').save(image_buffer, format='PNG')
        EventGalleryImage.objects.create(
            event=event,
            image=SimpleUploadedFile('recap-photo.png', image_buffer.getvalue(), content_type='image/png'),
        )

        recap_response = self.client.get(reverse('event-recap', args=[event.slug]))
        events_response = self.client.get(reverse('events'))
        detail_response = self.client.get(event.get_absolute_url())

        self.assertEqual(recap_response.status_code, 200)
        self.assertContains(recap_response, 'Event gallery')
        self.assertContains(recap_response, 'We welcomed the community for a hands-on session.')
        self.assertContains(recap_response, 'Attendees shared projects and ideas.')
        self.assertContains(recap_response, 'Watch on YouTube')
        self.assertContains(recap_response, event.youtube_recording_url)
        self.assertContains(events_response, reverse('event-recap', args=[event.slug]))
        self.assertRedirects(detail_response, reverse('event-recap', args=[event.slug]))

    def test_past_published_event_without_media_shows_recap_empty_state(self):
        event = Event.objects.create(
            title='Past event without media',
            slug='past-event-without-media',
            summary='A community gathering with no recap media yet.',
            start_date=timezone.localdate() - timedelta(days=3),
            is_published=True,
        )

        response = self.client.get(reverse('event-recap', args=[event.slug]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Photos and recording details have not been added yet.')

    def test_nonphysical_event_recap_does_not_show_gallery_photos(self):
        from PIL import Image

        event = Event.objects.create(
            title='Past online event recap',
            slug='past-online-event-recap',
            summary='A recording from an online event.',
            start_date=timezone.localdate() - timedelta(days=3),
            event_type=Event.EVENT_TYPE_ONLINE,
            youtube_recording_url='https://www.youtube.com/watch?v=recap123',
            is_published=True,
        )
        image_buffer = BytesIO()
        Image.new('RGB', (2, 2), color='green').save(image_buffer, format='PNG')
        EventGalleryImage.objects.create(
            event=event,
            image=SimpleUploadedFile('online-event-photo.png', image_buffer.getvalue(), content_type='image/png'),
        )

        response = self.client.get(reverse('event-recap', args=[event.slug]))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Event gallery')
        self.assertContains(response, 'Watch on YouTube')

    def test_sponsors_page_lists_sponsorship_options_and_active_sponsors(self):
        SiteConfiguration.objects.create(
            contact_email='sponsorship@example.org',
            contact_phone='+256 700 111222',
            contact_address='Kampala, Uganda',
        )
        Sponsor.objects.create(name='Active sponsor for page')
        Sponsor.objects.create(name='Inactive sponsor for page', is_active=False)

        response = self.client.get(reverse('sponsors'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'sponsorship-impact')
        self.assertContains(response, 'href="#partnership-options"')
        self.assertContains(response, 'sponsorship-action-icon')
        self.assertNotContains(response, 'id="sponsorship-packages"')
        self.assertNotContains(response, 'Sponsorship tiers')
        self.assertContains(response, 'id="sponsorship-contact-dialog"')
        self.assertContains(response, 'data-contact-modal-open')
        self.assertContains(response, 'sponsorship@example.org')
        self.assertContains(response, 'admin@pydata.org')
        self.assertContains(response, '+256 700 111222')
        self.assertContains(response, 'Kampala, Uganda')
        self.assertContains(response, 'financial aid, travel grants, and free tickets')
        self.assertContains(response, 'Local Meetup Hosts &amp; In-Kind Sponsors')
        self.assertContains(response, 'Diversity &amp; Scholarship Sponsors')
        self.assertContains(response, 'Community Partners')
        self.assertContains(response, 'Active sponsor for page')
        self.assertNotContains(response, 'Inactive sponsor for page')

    def test_homepage_links_to_sponsorship_options(self):
        response = self.client.get(reverse('home'))

        self.assertContains(response, f'href="{reverse("sponsors")}"')
        self.assertContains(response, 'Become a sponsor')

    def test_events_page_lists_only_published_upcoming_events(self):
        today = timezone.localdate()
        upcoming = Event.objects.create(
            title='Upcoming test event',
            slug='upcoming-test-event',
            summary='A useful community session.',
            start_date=today + timedelta(days=7),
            is_published=True,
        )
        Event.objects.create(
            title='Past test event',
            slug='past-test-event',
            summary='A previous session.',
            start_date=today - timedelta(days=1),
            is_published=True,
        )
        Event.objects.create(
            title='Draft test event',
            slug='draft-test-event',
            summary='Not published yet.',
            start_date=today + timedelta(days=14),
            is_published=False,
        )

        response = self.client.get(reverse('events'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'calendar.html')
        self.assertContains(response, upcoming.title)
        self.assertNotContains(response, 'Past test event')
        self.assertNotContains(response, 'Draft test event')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_rsvp_creates_ticket_and_sends_email(self):
        event = Event.objects.create(
            title='Ticket test event',
            slug='ticket-test-event',
            summary='A test gathering.',
            start_date=timezone.localdate() + timedelta(days=3),
            event_type=Event.EVENT_TYPE_HYBRID,
            location='Kampala, Uganda',
            map_url='https://maps.google.com/?q=kampala',
            online_meeting_url='https://meet.example.com/pydata',
            is_published=True,
        )

        self.client.post(
            reverse('add-ticket-to-cart', args=[event.slug]),
            {'ticket_package': 'free', 'quantity': '2'},
        )
        response = self.client.post(
            reverse('ticket-checkout', args=[event.slug]),
            {
                'full_name': 'Test Attendee',
                'email': 'attendee@example.com',
                'organization': 'PyData',
                'message': '',
            },
        )

        self.assertEqual(response.status_code, 302)
        rsvps = RSVP.objects.filter(email='attendee@example.com').order_by('pk')
        self.assertEqual(rsvps.count(), 2)
        redirect_response = self.client.get(response.url)
        self.assertContains(redirect_response, 'You’re on the list!')
        self.assertContains(redirect_response, f'PDK-{rsvps.first().pk:05d}')
        self.assertContains(redirect_response, 'Tickets emailed to')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('tickets', mail.outbox[0].subject.lower())
        self.assertIn('Map: https://maps.google.com/?q=kampala', mail.outbox[0].body)
        self.assertIn('Join online: https://meet.example.com/pydata', mail.outbox[0].body)
        calendar_attachment = next(
            attachment for attachment in mail.outbox[0].attachments
            if attachment.filename == 'pydata-kampala-event.ics'
        )
        self.assertIn('VALARM', calendar_attachment.content)
        self.assertIn('LOCATION:Kampala\\, Uganda', calendar_attachment.content)
        self.assertIn('https://meet.example.com/pydata', calendar_attachment.content)
        self.assertIn('https://maps.google.com/?q=kampala', calendar_attachment.content)

        event_page = self.client.get(reverse('event-detail', args=[event.slug]))
        self.assertContains(event_page, 'Hybrid')
        self.assertContains(event_page, 'View map pin')
        self.assertContains(event_page, 'Join online')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_paid_event_rsvp_uses_selected_ticket_package(self):
        event = Event.objects.create(
            title='Paid data conference',
            slug='paid-data-conference',
            summary='A paid community conference.',
            start_date=timezone.localdate() + timedelta(days=5),
            is_published=True,
            ticket_type=Event.TICKET_TYPE_PAID,
        )
        package = TicketPackage.objects.create(
            event=event,
            name='Early Bird',
            description='Discounted conference pass',
            price='25000.00',
            currency='UGX',
            quantity_available=100,
            is_active=True,
        )

        detail = self.client.get(reverse('event-detail', args=[event.slug]))
        self.assertContains(detail, 'Early Bird')
        self.assertContains(detail, 'UGX 25000')
        add_response = self.client.post(
            reverse('add-ticket-to-cart', args=[event.slug]),
            {'ticket_package': str(package.pk), 'quantity': '1'},
        )
        self.assertEqual(add_response.status_code, 302)
        cart_modal = self.client.get(reverse('event-detail', args=[event.slug]))
        self.assertContains(cart_modal, 'Tickets added to your cart')
        self.assertContains(cart_modal, 'Early Bird')
        self.assertContains(cart_modal, '1 × UGX 25000')
        self.assertContains(cart_modal, 'Remove')
        self.assertContains(cart_modal, 'Proceed to checkout')

        checkout = self.client.get(reverse('ticket-checkout', args=[event.slug]))
        self.assertContains(checkout, 'Paid checkout is not available yet')
        response = self.client.post(
            reverse('ticket-checkout', args=[event.slug]),
            {'full_name': 'Paid Attendee', 'email': 'paid-attendee@example.com'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(RSVP.objects.filter(email='paid-attendee@example.com').exists())
        self.assertTrue(mail.outbox == [])

    def test_event_slug_is_generated_and_featured_expired_event_is_hidden(self):
        featured = Event.objects.create(
            title='My Featured Community Event',
            summary='Featured test.',
            start_date=timezone.localdate(),
            end_date=timezone.localdate() + timedelta(days=2),
            is_published=True,
            show_on_homepage=True,
        )
        self.assertEqual(featured.slug, 'my-featured-community-event')

        response = self.client.get(reverse('home'))
        self.assertContains(response, 'My Featured Community Event')

        featured.end_date = timezone.localdate() - timedelta(days=1)
        featured.save()
        expired_response = self.client.get(reverse('home'))
        self.assertNotContains(expired_response, 'My Featured Community Event')


class ManagementPortalTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.admin = get_user_model().objects.create_superuser(
            username='management-admin',
            email='management@example.com',
            password='test-password',
        )
        self.event = Event.objects.create(
            title='Management route event',
            slug='management-route-event',
            summary='A management test event.',
            start_date=timezone.localdate() + timedelta(days=5),
            is_published=True,
        )
        self.client.force_login(self.admin)

    def create_portal_user(self, username, role_name):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group

        user = get_user_model().objects.create_user(
            username=username,
            email=f'{username}@example.com',
            password='test-password',
            is_staff=True,
        )
        user.groups.add(Group.objects.get(name=role_name))
        return user

    def test_management_routes_render(self):
        for name in ('dashboard', 'events', 'attendance', 'sponsors'):
            with self.subTest(name=name):
                response = self.client.get(reverse(f'management_portal:{name}'))
                self.assertEqual(response.status_code, 200)
                if name == 'dashboard':
                    self.assertContains(response, f'href="{reverse("management_portal:sponsors")}"')
                if name == 'events':
                    self.assertContains(response, f'href="{reverse("management_portal:sponsors")}"')
                    self.assertContains(response, 'class="active" href="/manage/events/"')
                if name == 'sponsors':
                    self.assertContains(response, f'href="{reverse("management_portal:events")}"')
                    self.assertContains(response, 'class="active" href="/manage/sponsors/"')
                    self.assertNotContains(response, 'class="portal-nav-link active" href="/manage/sponsors/"')

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_content_manager_has_tabs_and_sidebar_actions(self):
        response = self.client.get(reverse('management_portal:website-builder'))
        content = response.content.decode()

        self.assertContains(response, '>Content Manager</span>')
        sidebar = content[content.index('<aside id="portal-sidebar"'):content.index('</aside>')]
        self.assertIn('class="portal-nav-link active"', sidebar)
        self.assertIn('href="%s">＋ Add page</a>' % reverse('management_portal:page-builder-add'), sidebar)
        self.assertIn('href="%s">＋ Add form</a>' % reverse('management_portal:form-builder-add'), sidebar)
        self.assertContains(response, 'aria-label="Content Manager"')
        self.assertContains(response, 'class="active" href="%s">Website Builder</a>' % reverse('management_portal:website-builder'))
        self.assertNotContains(response, 'management-toolbar')

        website_content_response = self.client.get(reverse('admin:website_page_changelist'))
        self.assertEqual(website_content_response.status_code, 200)
        self.assertContains(website_content_response, 'class="active" href="%s">Website Content</a>' % reverse('admin:website_page_changelist'))
        self.assertContains(website_content_response, 'href="%s">Website Builder</a>' % reverse('management_portal:website-builder'))

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_logout_page_has_centered_brand_and_sign_in_link(self):
        response = self.client.post(reverse('admin:logout'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="logged-out"')
        self.assertContains(response, 'class="portal-logout-card"')
        self.assertContains(response, 'class="portal-logout-logo"')
        self.assertContains(response, 'href="%s">Log in again</a>' % reverse('admin:login'))
        self.assertContains(response, 'href="/">Return to PyData Kampala</a>')

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_event_management_rows_use_accessible_action_icons(self):
        for route_name in ('dashboard', 'events'):
            response = self.client.get(reverse(f'management_portal:{route_name}'))
            self.assertContains(response, f'aria-label="Attendance for {self.event.title}"')
            self.assertContains(response, f'aria-label="Edit {self.event.title}"')
            self.assertContains(response, f'aria-label="Delete {self.event.title}"')
            self.assertContains(response, 'aria-label="View website"')
            self.assertContains(response, 'aria-label="Log out"')
            self.assertContains(response, '<svg viewBox="0 0 24 24" aria-hidden="true">')

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_event_admin_change_page_renders_prepopulated_slug_field(self):
        response = self.client.get(reverse('admin:website_event_change', args=[self.event.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="slug"')

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_event_delete_requires_post_and_removes_related_data_and_gallery_file(self):
        from PIL import Image
        from tempfile import TemporaryDirectory

        image_buffer = BytesIO()
        Image.new('RGB', (2, 2), color='red').save(image_buffer, format='PNG')
        ticket = TicketPackage.objects.create(event=self.event, name='General')
        rsvp = RSVP.objects.create(
            event=self.event,
            ticket_package=ticket,
            full_name='Event attendee',
            email='attendee@example.com',
        )
        delete_url = reverse('management_portal:event-delete', args=[self.event.pk])

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            photo = EventGalleryImage.objects.create(
                event=self.event,
                image=SimpleUploadedFile('delete-event.png', image_buffer.getvalue(), content_type='image/png'),
            )
            photo_name = photo.image.name

            confirmation = self.client.get(delete_url)
            self.assertEqual(confirmation.status_code, 200)
            self.assertContains(confirmation, 'This action cannot be undone.')
            self.assertTrue(Event.objects.filter(pk=self.event.pk).exists())

            response = self.client.post(delete_url)

            self.assertEqual(response.status_code, 302)
            self.assertEqual(response['Location'], reverse('management_portal:events'))
            self.assertFalse(Event.objects.filter(pk=self.event.pk).exists())
            self.assertFalse(RSVP.objects.filter(pk=rsvp.pk).exists())
            self.assertFalse(TicketPackage.objects.filter(pk=ticket.pk).exists())
            self.assertFalse(EventGalleryImage.objects.filter(pk=photo.pk).exists())
            self.assertFalse(photo.image.storage.exists(photo_name))

    def test_event_portal_saves_and_removes_gallery_photos_and_youtube_recording(self):
        from PIL import Image
        from tempfile import TemporaryDirectory

        image_buffer = BytesIO()
        Image.new('RGB', (2, 2), color='orange').save(image_buffer, format='PNG')
        image_content = image_buffer.getvalue()
        recap_url = reverse('management_portal:post-event-recap', args=[self.event.pk])
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                recap_url,
                {
                    'post_event_recap': 'An inspiring event recap.',
                    'youtube_recording_url': 'https://youtu.be/management123',
                    'gallery_images': [
                        SimpleUploadedFile('event-photo.png', image_content, content_type='image/png'),
                    ],
                },
            )

            self.assertEqual(response.status_code, 302)
            self.assertEqual(response['Location'], reverse('management_portal:post-events'))
            photo = EventGalleryImage.objects.get(event=self.event)
            self.assertEqual(
                self.event.__class__.objects.get(pk=self.event.pk).youtube_recording_url,
                'https://youtu.be/management123',
            )
            self.assertEqual(
                self.event.__class__.objects.get(pk=self.event.pk).post_event_recap,
                'An inspiring event recap.',
            )

            removal_response = self.client.post(
                recap_url,
                {
                    'post_event_recap': 'An inspiring event recap.',
                    'youtube_recording_url': 'https://youtu.be/management123',
                    'remove_gallery_images': [str(photo.pk)],
                },
            )

            self.assertEqual(removal_response.status_code, 302)
            self.assertEqual(removal_response['Location'], reverse('management_portal:post-events'))
            self.assertFalse(EventGalleryImage.objects.filter(pk=photo.pk).exists())
            self.assertFalse(photo.image.storage.exists(photo.image.name))

    def test_event_portal_rejects_non_youtube_recording_link(self):
        from management_portal.forms import PostEventRecapForm

        form = PostEventRecapForm(data={
            'youtube_recording_url': 'https://videos.example.com/event',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('youtube_recording_url', form.errors)

    def test_event_portal_imports_images_from_a_public_drive_folder(self):
        from PIL import Image
        from tempfile import TemporaryDirectory

        image_buffer = BytesIO()
        Image.new('RGB', (2, 2), color='purple').save(image_buffer, format='PNG')
        image_data = image_buffer.getvalue()
        listing = json.dumps({
            'files': [{
                'id': 'public-image-id',
                'name': 'shared-photo.png',
                'mimeType': 'image/png',
                'size': str(len(image_data)),
            }],
        }).encode('utf-8')
        recap_url = reverse('management_portal:post-event-recap', args=[self.event.pk])

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root, GOOGLE_DRIVE_API_KEY='test-api-key'):
                with patch('website.google_drive.open_google_url') as mock_open:
                    mock_open.return_value.__enter__.return_value.read.side_effect = [
                        listing,
                        image_data,
                    ]
                    response = self.client.post(recap_url, {
                        'drive_folder_url': 'https://drive.google.com/drive/folders/public-folder-id',
                    })

        self.assertEqual(response.status_code, 302)
        photo = EventGalleryImage.objects.get(event=self.event)
        self.assertTrue(photo.image.name.endswith('.png'))
        self.assertEqual(mock_open.call_count, 2)

    def test_event_portal_rejects_non_drive_folder_link(self):
        from management_portal.forms import PostEventRecapForm

        form = PostEventRecapForm(data={
            'drive_folder_url': 'https://example.com/folder',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('drive_folder_url', form.errors)

    def test_event_form_limits_topics_to_five(self):
        from management_portal.forms import EventManagementForm

        form = EventManagementForm(data={
            'topics': 'Python, Data, Science, Community, Learning, Kampala',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('topics', form.errors)

    def test_event_management_form_saves_topics_and_speaker_details(self):
        from management_portal.forms import EventManagementForm

        form = EventManagementForm(data={
            'title': 'Featured speaker event',
            'category': Event.CATEGORY_MEETUP,
            'event_type': Event.EVENT_TYPE_PHYSICAL,
            'topics': 'Python, Data Science',
            'summary': 'A workshop led by a guest speaker.',
            'description': 'Learn from a data science practitioner.',
            'start_date': (timezone.localdate() + timedelta(days=7)).isoformat(),
            'speaker_name': 'Dr. A. Example',
            'speaker_title': 'Data Scientist',
            'speaker_bio': 'Works on open data projects.',
            'location': 'Kampala',
        })

        self.assertTrue(form.is_valid(), form.errors)
        event = form.save()
        self.assertEqual(event.topics, 'Python, Data Science')
        self.assertEqual(event.speaker_name, 'Dr. A. Example')
        self.assertEqual(event.speaker_title, 'Data Scientist')
        self.assertEqual(event.speaker_bio, 'Works on open data projects.')

    def test_sponsor_management_creates_sponsor_with_category(self):
        from tempfile import TemporaryDirectory
        from PIL import Image

        logo = BytesIO()
        Image.new('RGB', (1, 1), color='blue').save(logo, format='PNG')
        logo.seek(0)
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                reverse('management_portal:sponsor-add'),
                {
                    'name': 'Portal Community Sponsor',
                    'category': 'community',
                    'website_url': 'https://community.example.com',
                    'sponsorship_type': Sponsor.TYPE_DIVERSITY,
                    'package_tier': '',
                    'is_active': 'on',
                    'publish_locations': ['community'],
                    'display_order': '1',
                    'logo': SimpleUploadedFile('community-sponsor.png', logo.read(), content_type='image/png'),
                },
            )

            self.assertRedirects(response, reverse('management_portal:sponsors'))
            sponsor = Sponsor.objects.get(name='Portal Community Sponsor')
            self.assertTrue(sponsor.is_community_sponsor)
            self.assertTrue(sponsor.is_active)
            self.assertTrue(sponsor.show_on_homepage)
            self.assertTrue(sponsor.show_on_community_page)
            self.assertEqual(sponsor.sponsorship_type, Sponsor.TYPE_DIVERSITY)
            self.assertTrue(sponsor.logo.name)
            sponsor_list_response = self.client.get(reverse('management_portal:sponsors'))
            self.assertContains(sponsor_list_response, sponsor.name)
            self.assertContains(sponsor_list_response, 'Diversity &amp; Scholarship Sponsor')
            edit_event_response = self.client.get(
                reverse('management_portal:event-edit', args=[self.event.pk])
            )
            self.assertContains(edit_event_response, 'name="sponsors"')

    def test_sponsor_management_saves_conference_package_tier(self):
        response = self.client.post(
            reverse('management_portal:sponsor-add'),
            {
                'name': 'Platinum package sponsor',
                'category': 'event',
                'website_url': '',
                'sponsorship_type': Sponsor.TYPE_CONFERENCE,
                'package_tier': Sponsor.TIER_PLATINUM,
                'is_active': 'on',
                'publish_locations': [],
                'display_order': '0',
            },
        )

        self.assertRedirects(response, reverse('management_portal:sponsors'))
        sponsor = Sponsor.objects.get(name='Platinum package sponsor')
        self.assertEqual(sponsor.sponsorship_type, Sponsor.TYPE_CONFERENCE)
        self.assertEqual(sponsor.package_tier, Sponsor.TIER_PLATINUM)

    def test_sponsor_management_rejects_tier_for_nonconference_sponsorship(self):
        response = self.client.post(
            reverse('management_portal:sponsor-add'),
            {
                'name': 'Scholarship sponsor without conference package',
                'category': 'community',
                'website_url': '',
                'sponsorship_type': Sponsor.TYPE_DIVERSITY,
                'package_tier': Sponsor.TIER_GOLD,
                'is_active': 'on',
                'publish_locations': [],
                'display_order': '0',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Sponsor.objects.filter(name='Scholarship sponsor without conference package').exists())
        self.assertContains(response, 'Package tiers are only available for conference sponsorships.')

    def test_events_manager_can_manage_events_and_check_in_attendees(self):
        from management_portal.roles import EVENTS_MANAGER_ROLE

        manager = self.create_portal_user('events-manager', EVENTS_MANAGER_ROLE)
        rsvp = RSVP.objects.create(
            event=self.event,
            full_name='Manager Check-in Participant',
            email='manager-participant@example.com',
        )
        self.client.force_login(manager)

        response = self.client.get(reverse('management_portal:event-add'))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse('management_portal:proposal-reviews'))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse('admin-attendance'))
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse('admin-attendance'),
            {'action': 'check_in', 'rsvp_ids': [str(rsvp.pk)]},
        )
        self.assertEqual(response.status_code, 302)
        attendance = Attendance.objects.get(rsvp=rsvp)
        self.assertEqual(attendance.status, Attendance.STATUS_ATTENDED)
        self.assertEqual(attendance.recorded_by, manager)

        response = self.client.get(reverse('admin-search'), {'q': rsvp.full_name})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, rsvp.full_name)
        self.assertContains(response, 'RSVPs')
        self.assertNotContains(response, 'Accounts')

        response = self.client.get(reverse('management_portal:website-builder'))
        self.assertEqual(response.status_code, 302)

    def test_community_volunteer_is_read_only_for_published_events(self):
        from management_portal.roles import COMMUNITY_VOLUNTEER_ROLE

        volunteer_user = self.create_portal_user('community-volunteer', COMMUNITY_VOLUNTEER_ROLE)
        draft = Event.objects.create(
            title='Private Draft Event',
            slug='private-draft-event',
            summary='A private event draft.',
            start_date=timezone.localdate() + timedelta(days=8),
            is_published=False,
        )
        rsvp = RSVP.objects.create(
            event=self.event,
            full_name='Hidden Attendee Name',
            email='hidden-attendee@example.com',
        )
        submission = VolunteerSubmission.objects.create(
            full_name='Volunteer Applicant',
            email='applicant@example.com',
            interests='Community',
            skills='Organizing',
            availability='Weekends',
        )
        self.client.force_login(volunteer_user)

        response = self.client.get(reverse('management_portal:events'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.event.title)
        self.assertNotContains(response, draft.title)
        self.assertNotContains(response, rsvp.full_name)
        self.assertNotContains(response, 'New event')

        response = self.client.get(reverse('management_portal:event-add'))
        self.assertEqual(response.status_code, 403)
        response = self.client.get(reverse('admin-attendance'))
        self.assertEqual(response.status_code, 403)
        response = self.client.get(reverse('management_portal:volunteers'))
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse('management_portal:volunteers'),
            {'status': VolunteerSubmission.STATUS_CONTACTED, 'volunteer_ids': [str(submission.pk)]},
        )
        self.assertEqual(response.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.status, VolunteerSubmission.STATUS_CONTACTED)

        response = self.client.post(
            reverse('management_portal:volunteers'),
            {'status': VolunteerSubmission.STATUS_ACCEPTED, 'volunteer_ids': [str(submission.pk)]},
            follow=True,
        )
        self.assertContains(response, 'Use Accept and invite')
        submission.refresh_from_db()
        self.assertEqual(submission.status, VolunteerSubmission.STATUS_CONTACTED)

        response = self.client.get(reverse('admin-search'), {'q': draft.title})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['events']), [])
        response = self.client.get(reverse('admin-search'), {'q': rsvp.full_name})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['rsvps']), [])

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_accepting_volunteer_creates_role_account_and_one_time_password(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        from management_portal.roles import COMMUNITY_VOLUNTEER_ROLE
        from management_portal.models import PortalAccessProfile

        application = VolunteerSubmission.objects.create(
            full_name='Portal Volunteer',
            email='portal-volunteer@example.com',
            interests='Community',
            skills='Facilitation',
            availability='Weekends',
        )
        role = Group.objects.get(name=COMMUNITY_VOLUNTEER_ROLE)
        onboarding_url = reverse(
            'management_portal:volunteer-onboarding',
            args=[application.pk],
        )
        response = self.client.get(onboarding_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Assign to event')
        self.assertContains(response, 'Accept &amp; send portal invite')
        self.assertContains(response, 'Create user account')
        self.assertContains(response, reverse('admin:auth_user_add'))

        response = self.client.post(
            onboarding_url,
            {'role': role.pk, 'event': self.event.pk},
        )
        self.assertRedirects(response, reverse('management_portal:volunteers'))

        application.refresh_from_db()
        portal_user = get_user_model().objects.get(email=application.email)
        self.assertEqual(application.status, VolunteerSubmission.STATUS_ACCEPTED)
        self.assertEqual(application.assigned_event, self.event)
        self.assertEqual(application.portal_user, portal_user)
        self.assertTrue(portal_user.is_active)
        self.assertTrue(portal_user.is_staff)
        self.assertTrue(portal_user.has_usable_password())
        self.assertTrue(portal_user.groups.filter(pk=role.pk).exists())
        profile = PortalAccessProfile.objects.get(user=portal_user)
        self.assertTrue(profile.must_change_password)
        self.assertFalse(profile.temporary_password_used)
        response = self.client.get(reverse('management_portal:volunteers'))
        self.assertContains(response, reverse('admin:auth_user_change', args=[portal_user.pk]))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('accepted', mail.outbox[0].subject.lower())
        self.assertIn(self.event.title, mail.outbox[0].body)
        self.assertIn(f'Username: {portal_user.get_username()}', mail.outbox[0].body)
        self.assertIn('Temporary one-time password:', mail.outbox[0].body)
        self.assertIn('/admin/login/', mail.outbox[0].body)

        temporary_password = next(
            line.split(': ', 1)[1]
            for line in mail.outbox[0].body.splitlines()
            if line.startswith('Temporary one-time password: ')
        )
        self.assertTrue(portal_user.check_password(temporary_password))

        self.client.logout()
        response = self.client.post(
            reverse('admin:login'),
            {
                'username': portal_user.get_username(),
                'password': temporary_password,
                'next': reverse('management_portal:dashboard'),
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200, response.redirect_chain)
        self.assertEqual(response.request['PATH_INFO'], reverse('management_portal:first-login-password'))
        self.assertContains(response, 'Your temporary password has been used')
        profile.refresh_from_db()
        self.assertTrue(profile.temporary_password_used)
        portal_user.refresh_from_db()
        self.assertFalse(portal_user.has_usable_password())

        new_password = 'A-different-strong-password-2026!'
        response = self.client.post(
            reverse('management_portal:first-login-password'),
            {'new_password1': new_password, 'new_password2': new_password},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.request['PATH_INFO'], reverse('admin:index'))
        profile.refresh_from_db()
        portal_user.refresh_from_db()
        self.assertFalse(profile.must_change_password)
        self.assertTrue(portal_user.check_password(new_password))
        self.assertFalse(portal_user.check_password(temporary_password))

    @override_settings(EMAIL_BACKEND='website.email_backend.GmailAPIEmailBackend')
    def test_failed_volunteer_invite_does_not_save_role_or_acceptance(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        from management_portal.roles import COMMUNITY_VOLUNTEER_ROLE

        application = VolunteerSubmission.objects.create(
            full_name='Invite Failure Volunteer',
            email='invite-failure@example.com',
            interests='Community',
            skills='Organizing',
            availability='Weekends',
        )
        role = Group.objects.get(name=COMMUNITY_VOLUNTEER_ROLE)
        with self.assertLogs('management_portal.views', level='ERROR'):
            response = self.client.post(
                reverse('management_portal:volunteer-onboarding', args=[application.pk]),
                {'role': role.pk, 'event': ''},
                follow=True,
            )

        self.assertContains(response, 'The invitation was not sent')
        application.refresh_from_db()
        self.assertEqual(application.status, VolunteerSubmission.STATUS_NEW)
        self.assertIsNone(application.portal_user)
        self.assertFalse(get_user_model().objects.filter(email=application.email).exists())

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_community_volunteer_cannot_grant_events_manager_role(self):
        from django.contrib.auth.models import Group
        from management_portal.roles import COMMUNITY_VOLUNTEER_ROLE, EVENTS_MANAGER_ROLE

        manager_user = self.create_portal_user('volunteer-onboarder', COMMUNITY_VOLUNTEER_ROLE)
        application = VolunteerSubmission.objects.create(
            full_name='Restricted Role Applicant',
            email='restricted-role@example.com',
            interests='Community',
            skills='Organizing',
            availability='Weekends',
        )
        events_manager_group = Group.objects.get(name=EVENTS_MANAGER_ROLE)
        self.client.force_login(manager_user)

        response = self.client.post(
            reverse('management_portal:volunteer-onboarding', args=[application.pk]),
            {'role': events_manager_group.pk, 'event': ''},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Select a valid choice')
        application.refresh_from_db()
        self.assertEqual(application.status, VolunteerSubmission.STATUS_NEW)
        self.assertIsNone(application.portal_user)

    def test_email_settings_require_superuser(self):
        response = self.client.get(reverse('management_portal:email-settings'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Contact details and logo')
        self.assertContains(response, 'Public contact email')
        self.assertContains(response, 'Finish Gmail setup')
        self.assertContains(response, 'GMAIL_TOKEN_ENCRYPTION_KEY')
        self.assertContains(response, 'MEETUP_OAUTH_CLIENT_ID')
        self.assertContains(response, '/manage/settings/meetup/callback/')

        from django.contrib.auth import get_user_model
        staff_user = get_user_model().objects.create_user(
            username='regular-staff',
            email='staff@example.com',
            password='test-password',
            is_staff=True,
        )
        self.client.force_login(staff_user)
        response = self.client.get(reverse('management_portal:email-settings'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response['Location'])

    def test_site_configuration_updates_public_logo_and_contact_details(self):
        from PIL import Image
        from tempfile import TemporaryDirectory

        image_buffer = BytesIO()
        Image.new('RGB', (4, 2), color='blue').save(image_buffer, format='PNG')
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                reverse('management_portal:email-settings'),
                {
                    'action': 'save_site_configuration',
                    'contact_email': 'community@example.org',
                    'contact_phone': '+256 700 111222',
                    'contact_address': 'Kampala, Uganda',
                    'logo': SimpleUploadedFile(
                        'community-logo.png',
                        image_buffer.getvalue(),
                        content_type='image/png',
                    ),
                },
            )

            self.assertRedirects(response, reverse('management_portal:email-settings'))
            configuration = SiteConfiguration.objects.get(pk=1)
            self.assertEqual(configuration.contact_email, 'community@example.org')
            self.assertEqual(configuration.contact_phone, '+256 700 111222')
            self.assertEqual(configuration.contact_address, 'Kampala, Uganda')
            self.assertTrue(configuration.logo.name)

            home_response = self.client.get(reverse('home'))
            self.assertContains(home_response, configuration.logo.url)
            self.assertContains(home_response, 'mailto:community@example.org')
            self.assertContains(home_response, '+256 700 111222')
            self.assertContains(home_response, 'Kampala, Uganda')
            self.assertContains(
                self.client.get(reverse('sponsors')),
                'mailto:community@example.org?subject=PyData%20Kampala%20sponsorship',
            )

    @override_settings(
        MEETUP_OAUTH_CLIENT_ID='meetup-client-id',
        MEETUP_OAUTH_CLIENT_SECRET='meetup-client-secret',
        GMAIL_TOKEN_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=',
    )
    def test_meetup_connect_redirect_uses_configured_oauth_client(self):
        response = self.client.get(reverse('management_portal:meetup-connect'))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith('https://secure.meetup.com/oauth2/authorize?'))
        self.assertIn('client_id=meetup-client-id', response['Location'])
        self.assertIn('redirect_uri=http%3A%2F%2Ftestserver%2Fmanage%2Fsettings%2Fmeetup%2Fcallback%2F', response['Location'])
        self.assertIn('scope=basic', response['Location'])

    def test_meetup_callback_rejects_mismatched_oauth_state(self):
        session = self.client.session
        session['meetup_oauth_state'] = 'expected-state'
        session['meetup_oauth_started'] = timezone.now().timestamp()
        session.save()

        response = self.client.get(
            reverse('management_portal:meetup-callback'),
            {'state': 'attacker-state', 'code': 'authorization-code'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(MeetupAccountConnection.objects.exists())

    @override_settings(
        MEETUP_OAUTH_CLIENT_ID='meetup-client-id',
        MEETUP_OAUTH_CLIENT_SECRET='meetup-client-secret',
        GMAIL_TOKEN_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=',
    )
    @patch(
        'website.meetup.urlopen',
        return_value=BytesIO(b'{"access_token":"meetup-access-token","refresh_token":"meetup-refresh-token"}'),
    )
    def test_meetup_callback_encrypts_token_after_valid_state(self, mock_urlopen):
        session = self.client.session
        session['meetup_oauth_state'] = 'expected-state'
        session['meetup_oauth_started'] = timezone.now().timestamp()
        session.save()

        response = self.client.get(
            reverse('management_portal:meetup-callback'),
            {'state': 'expected-state', 'code': 'authorization-code'},
        )

        self.assertEqual(response.status_code, 302)
        connection = MeetupAccountConnection.objects.get(pk=1)
        self.assertNotIn('meetup-access-token', connection.encrypted_token_data)
        self.assertEqual(
            json.loads(decrypt_secret(connection.encrypted_token_data)),
            {'access_token': 'meetup-access-token', 'refresh_token': 'meetup-refresh-token'},
        )
        self.assertIn('grant_type=authorization_code', mock_urlopen.call_args[0][0].data.decode('ascii'))

    @override_settings(GMAIL_TOKEN_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=', MEETUP_API_TOKEN='')
    @patch(
        'website.meetup.urlopen',
        return_value=BytesIO(
            b'{"data":{"groupByUrlname":{"events":{"edges":[{"node":{"title":"Linked Meetup event",'
            b'"eventUrl":"https://www.meetup.com/pydata-kampala/events/456/",'
            b'"dateTime":"2027-01-20T18:00:00+03:00","description":"A linked event."}}]}}}}'
        ),
    )
    def test_linked_meetup_account_supplies_live_event_feed_token(self, mock_urlopen):
        MeetupAccountConnection.objects.create(
            pk=1,
            encrypted_token_data=encrypt_secret(json.dumps({'access_token': 'linked-meetup-token'})),
            connected_by=self.admin,
        )

        response = self.client.get(reverse('meetups'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Linked Meetup event')
        self.assertEqual(
            mock_urlopen.call_args[0][0].headers['Authorization'],
            'Bearer linked-meetup-token',
        )

    @override_settings(
        GMAIL_TOKEN_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=',
        MEETUP_API_TOKEN='',
        MEETUP_OAUTH_CLIENT_ID='meetup-client-id',
        MEETUP_OAUTH_CLIENT_SECRET='meetup-client-secret',
    )
    @patch(
        'website.meetup.urlopen',
        side_effect=[
            BytesIO(b'{"access_token":"refreshed-access-token","expires_in":3600}'),
            BytesIO(b'{"data":{"groupByUrlname":{"events":{"edges":[]}}}}'),
        ],
    )
    def test_expired_meetup_token_is_refreshed_before_loading_events(self, mock_urlopen):
        MeetupAccountConnection.objects.create(
            pk=1,
            encrypted_token_data=encrypt_secret(json.dumps({
                'access_token': 'expired-access-token',
                'refresh_token': 'meetup-refresh-token',
                'expires_at': timezone.now().timestamp() - 120,
            })),
            connected_by=self.admin,
        )

        response = self.client.get(reverse('meetups'))

        self.assertEqual(response.status_code, 200)
        refresh_request = mock_urlopen.call_args_list[0][0][0]
        self.assertIn('grant_type=refresh_token', refresh_request.data.decode('ascii'))
        self.assertEqual(
            mock_urlopen.call_args_list[1][0][0].headers['Authorization'],
            'Bearer refreshed-access-token',
        )
        stored_tokens = json.loads(decrypt_secret(
            MeetupAccountConnection.objects.get(pk=1).encrypted_token_data,
        ))
        self.assertEqual(stored_tokens['refresh_token'], 'meetup-refresh-token')

    @override_settings(GMAIL_TOKEN_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=')
    def test_gmail_token_is_encrypted_before_storage(self):
        token = 'refresh-token-value'
        encrypted = encrypt_refresh_token(token)
        self.assertNotEqual(encrypted, token)
        self.assertEqual(decrypt_refresh_token(encrypted), token)

    def test_gmail_callback_rejects_mismatched_oauth_state(self):
        session = self.client.session
        session['gmail_oauth_state'] = 'expected-state'
        session['gmail_oauth_verifier'] = 'pkce-verifier'
        session['gmail_oauth_started'] = timezone.now().timestamp()
        session.save()

        response = self.client.get(
            reverse('management_portal:gmail-callback'),
            {'state': 'attacker-state', 'code': 'authorization-code'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(GmailAccountConnection.objects.exists())

    @override_settings(
        GMAIL_OAUTH_CLIENT_ID='',
        GMAIL_OAUTH_CLIENT_SECRET='',
        GMAIL_TOKEN_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=',
    )
    def test_oauth_client_json_upload_is_encrypted_and_enables_connect(self):
        redirect_uri = 'http://testserver/manage/settings/email/callback/'
        response = self.client.get(reverse('management_portal:email-settings'))
        self.assertContains(response, redirect_uri)

        client_secret = 'secret-from-json'
        client_file = SimpleUploadedFile(
            'client_secret.json',
            json.dumps({
                'web': {
                    'client_id': 'test-client-id',
                    'client_secret': client_secret,
                    'redirect_uris': [redirect_uri],
                },
            }).encode('utf-8'),
            content_type='application/json',
        )

        response = self.client.post(
            reverse('management_portal:email-settings'),
            {'action': 'upload_oauth_client', 'oauth_client_file': client_file},
        )

        self.assertEqual(response.status_code, 302)
        config = GmailOAuthClientConfiguration.objects.get(pk=1)
        self.assertNotIn(client_secret, config.encrypted_credentials)
        self.assertEqual(
            json.loads(decrypt_secret(config.encrypted_credentials)),
            {'client_id': 'test-client-id', 'client_secret': client_secret},
        )
        response = self.client.get(reverse('management_portal:email-settings'))
        self.assertContains(response, 'Connect Gmail')

    def test_proposal_review_route_updates_status_and_event(self):
        proposal = ProposalSubmission.objects.create(
            event=self.event,
            full_name='Review Speaker',
            email='review-speaker@example.com',
            proposal_title='Reviewable proposal',
            proposal_type='talk',
            abstract='A proposal requiring a review decision.',
        )
        response = self.client.get(reverse('management_portal:proposal-reviews'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Reviewable proposal')

        response = self.client.post(
            reverse('management_portal:proposal-review-detail', args=[proposal.pk]),
            {
                'status': ProposalSubmission.STATUS_ACCEPTED,
                'event': str(self.event.pk),
                'reviewer_notes': 'Accepted for the community event.',
            },
        )
        self.assertEqual(response.status_code, 302)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, ProposalSubmission.STATUS_ACCEPTED)
        self.assertEqual(proposal.reviewer_notes, 'Accepted for the community event.')
        self.assertEqual(proposal.reviewed_by, self.admin)

    def test_event_create_route(self):
        response = self.client.post(
            reverse('management_portal:event-add'),
            {
                'title': 'Created through management',
                'slug': 'created-through-management',
                'category': Event.CATEGORY_MEETUP,
                'summary': 'A new management event.',
                'start_date': timezone.localdate() + timedelta(days=10),
                'is_published': True,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Event.objects.filter(slug='created-through-management').exists())

    def test_event_form_offers_requested_categories(self):
        response = self.client.get(reverse('management_portal:event-add'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Meetups')
        self.assertContains(response, 'Conference')
        self.assertContains(response, 'Weekly Hangouts')
        self.assertContains(response, 'Physical')
        self.assertContains(response, 'Online')
        self.assertContains(response, 'Hybrid')

    def test_online_and_hybrid_events_require_a_meeting_url(self):
        response = self.client.post(
            reverse('management_portal:event-add'),
            {
                'title': 'Online workshop',
                'category': Event.CATEGORY_MEETUP,
                'event_type': Event.EVENT_TYPE_ONLINE,
                'summary': 'An online session.',
                'start_date': timezone.localdate() + timedelta(days=12),
                'is_published': True,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Add the online meeting link')
        self.assertFalse(Event.objects.filter(title='Online workshop').exists())

    def test_event_create_saves_paid_ticket_package(self):
        response = self.client.post(
            reverse('management_portal:event-add'),
            {
                'title': 'Paid Workshop Package Test',
                'category': Event.CATEGORY_CONFERENCE,
                'summary': 'A ticketed workshop.',
                'start_date': timezone.localdate() + timedelta(days=14),
                'is_published': True,
                'ticket_type': Event.TICKET_TYPE_PAID,
                'package_name': ['Early Bird'],
                'package_description': ['Discounted pass'],
                'package_price': ['25000'],
                'package_currency': ['UGX'],
                'package_quantity': ['20'],
                'package_active': ['0'],
                'package_id': [''],
            },
        )

        self.assertEqual(response.status_code, 302)
        event = Event.objects.get(slug='paid-workshop-package-test')
        package = event.ticket_packages.get()
        self.assertEqual(package.name, 'Early Bird')
        self.assertEqual(package.price, 25000)
        self.assertEqual(package.quantity_available, 20)
        self.assertTrue(package.is_active)

    def test_event_attendance_route_is_linked_to_event(self):
        rsvp = RSVP.objects.create(
            event=self.event,
            full_name='Event Participant',
            email='event-participant@example.com',
        )
        response = self.client.get(
            reverse('management_portal:event-attendance', args=[self.event.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, rsvp.full_name)

    def test_event_ticket_list_is_printable_and_searchable(self):
        attendee = RSVP.objects.create(
            event=self.event,
            full_name='Ticket List Participant',
            email='ticket-list@example.com',
        )

        response = self.client.get(
            reverse('management_portal:event-tickets', args=[self.event.pk]),
            {'q': 'Ticket List Participant'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Print attendee list')
        self.assertContains(response, attendee.full_name)
        self.assertContains(response, f'PDK-{attendee.pk:05d}')

    def test_page_and_form_builder_routes_render(self):
        response = self.client.get(reverse('management_portal:website-builder'))
        self.assertEqual(response.status_code, 200)

        response = self.client.get(reverse('management_portal:page-builder-add'))
        self.assertEqual(response.status_code, 200)

        response = self.client.get(reverse('management_portal:form-builder-add'))
        self.assertEqual(response.status_code, 200)

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_builder_lists_have_edit_delete_and_preview_actions(self):
        page = Page.objects.create(
            title='Builder actions page',
            slug='builder-actions-page',
            heading='Builder actions page',
            intro='Page used to verify builder row actions.',
        )
        website_form = WebsiteForm.objects.create(
            title='Builder actions form',
            slug='builder-actions-form',
        )

        response = self.client.get(reverse('management_portal:website-builder'))

        self.assertEqual(response.status_code, 200)
        for action in ('Edit', 'Preview', 'Delete'):
            self.assertContains(response, f'aria-label="{action} page {page.title}"')
            self.assertContains(response, f'aria-label="{action} form {website_form.title}"')
        self.assertContains(
            response,
            f'href="{reverse("management_portal:page-builder-preview", args=[page.pk])}"',
        )
        self.assertContains(
            response,
            f'href="{reverse("management_portal:page-builder-edit", args=[page.pk])}#page-code-editor"',
        )
        self.assertContains(
            response,
            f'href="{reverse("admin:website_page_delete", args=[page.pk])}"',
        )
        self.assertContains(
            response,
            f'href="{reverse("management_portal:form-preview", args=[website_form.pk])}"',
        )
        self.assertContains(
            response,
            f'href="{reverse("admin:website_websiteform_delete", args=[website_form.pk])}"',
        )

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_page_code_editor_previews_and_publishes_saved_code(self):
        page = Page.objects.create(
            title='Code editor page',
            slug='code-editor-page',
            heading='Code editor page',
            intro='Page content before code editing.',
            is_published=False,
        )

        edit_response = self.client.get(
            reverse('management_portal:page-builder-edit', args=[page.pk]),
        )
        self.assertContains(edit_response, 'id="page-code-editor"')
        self.assertContains(edit_response, 'data-code-mode-available="true"')
        self.assertContains(edit_response, 'data-page-edit-mode="visual"')
        self.assertContains(edit_response, 'id="builder-inline-preview"')
        self.assertContains(edit_response, 'Open full code preview')
        self.assertContains(edit_response, 'Save &amp; publish')

        save_response = self.client.post(
            reverse('management_portal:page-builder-edit', args=[page.pk]),
            {
                'title': page.title,
                'slug': page.slug,
                'heading': page.heading,
                'intro': page.intro,
                'builder_layout': '[{"type":"hero"}]',
                'custom_html': '<section class="code-page">Code-authored section</section>',
                'custom_css': '.code-page { color: #123456; }',
                'publish_now': '1',
            },
        )

        self.assertEqual(save_response.status_code, 302)
        page.refresh_from_db()
        self.assertTrue(page.is_published)
        self.assertEqual(
            page.custom_html,
            '<section class="code-page">Code-authored section</section>',
        )
        self.assertEqual(page.custom_css, '.code-page { color: #123456; }')
        public_response = self.client.get(reverse('website-page', args=[page.slug]))
        self.assertContains(public_response, 'Code-authored section')
        self.assertContains(public_response, '.page-custom-code .code-page')

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_code_mode_replaces_visual_components_and_preserves_page_metadata(self):
        page = Page.objects.create(
            title='Code mode page',
            slug='code-mode-page',
            heading='Visual heading that should not render',
            intro='Visual intro that should not render',
            builder_layout=[{'type': 'hero'}],
        )
        page.sections.create(title='Existing card', description='Preserve this section.')

        response = self.client.post(
            reverse('management_portal:page-builder-edit', args=[page.pk]),
            {
                'code_mode': '1',
                'custom_html': '<article class="code-only">Built with code</article>',
                'custom_css': '.code-only { color: #123456; }',
                'publish_now': '1',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].endswith('#page-code-editor'))
        page.refresh_from_db()
        self.assertTrue(page.code_mode)
        self.assertTrue(page.is_published)
        self.assertEqual(page.title, 'Code mode page')
        self.assertEqual(page.builder_layout, [{'type': 'hero'}])
        self.assertEqual(page.sections.count(), 1)

        public_response = self.client.get(reverse('website-page', args=[page.slug]))
        self.assertContains(public_response, 'Built with code')
        self.assertContains(public_response, '.page-custom-code .code-only')
        self.assertNotContains(public_response, 'class="page-hero"')
        self.assertNotContains(public_response, 'Visual heading that should not render')

        draft_preview = self.client.post(
            reverse('management_portal:page-builder-test-preview'),
            {
                'title': 'Code preview',
                'heading': 'Hidden generated heading',
                'intro': 'Hidden generated intro',
                'builder_layout': '[{"type":"hero"}]',
                'custom_html': '<main class="code-preview">Unsaved code preview</main>',
                'code_mode': '1',
            },
        )
        self.assertContains(draft_preview, 'Unsaved code preview')
        self.assertNotContains(draft_preview, 'class="page-hero"')

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_form_preview_and_submission_results_are_staff_only(self):
        website_form = WebsiteForm.objects.create(
            title='Volunteer interest',
            slug='volunteer-interest',
            description='Tell us how you would like to help.',
        )
        WebsiteFormField.objects.create(
            form=website_form,
            label='Full name',
            field_type='text',
            required=True,
        )
        FormSubmission.objects.create(
            form=website_form,
            data={'Full name': 'Preview Tester'},
        )

        edit_response = self.client.get(
            reverse('management_portal:form-builder-edit', args=[website_form.pk]),
        )
        self.assertContains(edit_response, 'Preview the live form')
        self.assertContains(edit_response, 'Preview saved version')
        self.assertContains(edit_response, 'View responses (1)')
        builder_response = self.client.get(reverse('management_portal:website-builder'))
        self.assertContains(builder_response, 'Responses (1)')

        preview_response = self.client.get(
            reverse('management_portal:form-preview', args=[website_form.pk]),
        )
        self.assertEqual(preview_response.status_code, 200)
        self.assertContains(preview_response, 'This staff-only preview does not accept submissions.')
        self.assertContains(preview_response, '<section class="page-hero">')
        self.assertContains(preview_response, 'Full name')
        self.assertNotContains(preview_response, 'disabled')
        self.assertNotContains(preview_response, 'name="csrfmiddlewaretoken"')
        self.assertEqual(
            self.client.get(reverse('website-form', args=[website_form.slug])).status_code,
            404,
        )

        responses_page = self.client.get(
            reverse('management_portal:form-submissions', args=[website_form.pk]),
        )
        self.assertEqual(responses_page.status_code, 200)
        self.assertContains(responses_page, 'Preview Tester')
        self.assertContains(responses_page, 'View response')

        submission = website_form.submissions.get()
        detail_page = self.client.get(
            reverse(
                'management_portal:form-submission-detail',
                args=[website_form.pk, submission.pk],
            ),
        )
        self.assertEqual(detail_page.status_code, 200)
        self.assertContains(detail_page, 'Full name')
        self.assertContains(detail_page, 'Preview Tester')

        anonymous_client = self.client_class()
        self.assertEqual(
            anonymous_client.get(
                reverse('management_portal:form-submissions', args=[website_form.pk]),
            ).status_code,
            302,
        )
        self.assertEqual(
            anonymous_client.get(
                reverse(
                    'management_portal:form-submission-detail',
                    args=[website_form.pk, submission.pk],
                ),
            ).status_code,
            302,
        )

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_form_builder_unsaved_preview_uses_visitor_facing_form_template(self):
        response = self.client.post(
            reverse('management_portal:form-builder-test-preview'),
            {
                'title': 'Draft registration form',
                'slug': 'draft-registration-form',
                'description': 'Preview the full public form.',
                'submit_label': 'Register interest',
                'theme_primary': '#166534',
                'theme_accent': '#84cc16',
                'theme_background': '#f7fee7',
                'field_label': ['Name', 'Email'],
                'field_type': ['text', 'email'],
                'field_placeholder': ['Your name', 'you@example.com'],
                'field_choices': ['', ''],
                'field_required': ['0', '1'],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'website_form.html')
        self.assertContains(response, '<section class="page-hero">')
        self.assertContains(response, 'Draft registration form')
        self.assertContains(response, 'Preview the full public form.')
        self.assertContains(response, 'name="Name"')
        self.assertContains(response, 'name="Email"')
        self.assertContains(response, 'Register interest')
        self.assertContains(response, '--builder-primary: #166534')
        self.assertNotContains(response, 'This staff-only preview does not accept submissions.')
        self.assertNotContains(response, 'disabled')
        self.assertNotContains(response, 'name="csrfmiddlewaretoken"')
        self.assertFalse(WebsiteForm.objects.filter(slug='draft-registration-form').exists())

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_form_builder_unsaved_code_preview_renders_custom_html_and_saved_fields(self):
        response = self.client.post(
            reverse('management_portal:form-builder-test-preview'),
            {
                'title': 'Code preview form',
                'slug': 'code-preview-form',
                'code_mode': '1',
                'custom_html': (
                    '<section class="preview-heading"><h1>Preview heading</h1>'
                    '<div data-form-fields="true"></div></section>'
                ),
                'custom_css': '.preview-heading { color: #123456; }',
                'submit_label': 'Send response',
                'field_label': ['Name'],
                'field_type': ['text'],
                'field_placeholder': ['Your name'],
                'field_choices': [''],
                'field_required': ['0'],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'website_form.html')
        self.assertContains(response, 'Preview heading')
        self.assertContains(response, 'name="Name"')
        self.assertContains(response, 'Send response')
        self.assertContains(response, '.form-code-content .preview-heading')
        self.assertNotContains(response, 'name="csrfmiddlewaretoken"')
        self.assertFalse(WebsiteForm.objects.filter(slug='code-preview-form').exists())

    def test_page_builder_generates_slug_and_previews_saved_draft(self):
        Page.objects.create(
            title='Community Guide',
            slug='community-guide',
            heading='Existing page',
            intro='An existing page.',
        )
        response = self.client.post(
            reverse('management_portal:page-builder-add'),
            {
                'title': 'Community Guide',
                'slug': '',
                'heading': 'A new community guide',
                'intro': 'Preview this page before publishing.',
                'action_label': 'Join the community',
                'builder_layout': '[{"type":"callout"}]',
            },
        )

        page = Page.objects.get(slug='community-guide-2')
        self.assertEqual(page.action_route, 'join')
        self.assertRedirects(
            response,
            reverse('management_portal:page-builder-edit', args=[page.pk]),
            fetch_redirect_response=False,
        )
        edit_response = self.client.get(response['Location'])
        self.assertContains(edit_response, 'Preview page')
        self.assertContains(edit_response, 'community-guide-2')

        preview_response = self.client.get(
            reverse('management_portal:page-builder-preview', args=[page.pk]),
        )
        self.assertEqual(preview_response.status_code, 200)
        self.assertContains(preview_response, 'Page preview')
        self.assertContains(preview_response, 'A new community guide')
        self.assertContains(preview_response, 'href="/join/"')
        self.assertEqual(
            self.client.get(reverse('website-page', args=[page.slug])).status_code,
            404,
        )

        anonymous_client = self.client_class()
        anonymous_response = anonymous_client.get(
            reverse('management_portal:page-builder-preview', args=[page.pk]),
        )
        self.assertEqual(anonymous_response.status_code, 302)

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_page_builder_saves_and_sanitizes_custom_html_and_css(self):
        response = self.client.post(
            reverse('management_portal:page-builder-add'),
            {
                'title': 'Custom Code Page',
                'slug': 'custom-code-page',
                'heading': 'A custom code page',
                'intro': 'A page with optional custom markup.',
                'builder_layout': '[{"type":"hero"}]',
                'is_published': 'on',
                'custom_html': (
                    '<section class="custom-card"><h2>Custom section</h2>'
                    '<script>alert(1)</script>'
                    '<a href="javascript:alert(1)">Unsafe link</a></section>'
                ),
                'custom_css': (
                    '.custom-card { color: #123456; '
                    'background: url("https://example.com/image.png"); } '
                    '@import url("https://example.com/external.css");'
                    '</style><script>alert(2)</script>'
                ),
            },
        )

        page = Page.objects.get(slug='custom-code-page')
        self.assertEqual(page.custom_html, (
            '<section class="custom-card"><h2>Custom section</h2>'
            '<script>alert(1)</script>'
            '<a href="javascript:alert(1)">Unsafe link</a></section>'
        ))
        self.assertEqual(page.custom_css, (
            '.custom-card { color: #123456; '
            'background: url("https://example.com/image.png"); } '
            '@import url("https://example.com/external.css");'
            '</style><script>alert(2)</script>'
        ))

        edit_response = self.client.get(response['Location'])
        self.assertContains(edit_response, 'Code editor')
        self.assertContains(edit_response, 'name="custom_html"')
        self.assertContains(edit_response, 'name="custom_css"')

        public_response = self.client.get(reverse('website-page', args=[page.slug]))
        self.assertContains(public_response, '<section class="page-custom-code">')
        self.assertContains(public_response, '<h2>Custom section</h2>')
        self.assertNotContains(public_response, '<script>')
        self.assertNotContains(public_response, 'javascript:')
        self.assertContains(public_response, '.page-custom-code .custom-card')
        self.assertContains(public_response, 'color: #123456')
        self.assertNotContains(public_response, 'url(')
        self.assertNotContains(public_response, '@import')
        self.assertNotContains(public_response, '</style><script>')

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_page_builder_can_preview_unsaved_draft_without_publishing(self):
        response = self.client.post(
            reverse('management_portal:page-builder-test-preview'),
            {
                'title': 'Draft preview',
                'heading': 'Test this page before publishing',
                'intro': 'This preview should not save the page.',
                'builder_layout': '[{"type":"cards"}]',
                'section_title': ['Preview card'],
                'section_description': ['A section shown in the draft preview.'],
                'custom_html': '<div class="draft-block">Custom preview block</div>',
                'custom_css': '.draft-block { color: #123456; }',
                'theme_primary': '#1677b9',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test this page before publishing')
        self.assertContains(response, 'Preview card')
        self.assertContains(response, 'Custom preview block')
        self.assertContains(response, '.page-custom-code .draft-block')
        self.assertContains(response, 'Page preview')
        self.assertFalse(Page.objects.filter(title='Draft preview').exists())
        self.assertEqual(
            self.client.get(reverse('management_portal:page-builder-test-preview')).status_code,
            405,
        )

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_builder_creates_page_and_form(self):
        page_response = self.client.post(
            reverse('management_portal:page-builder-add'),
            {
                'title': 'Builder Page',
                'slug': 'builder-page',
                'heading': 'Built with the website builder',
                'intro': 'A page created by the builder.',
                'section_title': ['One', 'Two'],
                'section_description': ['First section', 'Second section'],
                'builder_layout': '[{"type":"hero"},{"type":"cards"},{"type":"callout"}]',
                'theme_primary': '#6d28d9',
                'theme_accent': '#ec4899',
                'theme_background': '#faf5ff',
                'is_published': 'on',
            },
        )
        self.assertEqual(page_response.status_code, 302)
        page = Page.objects.get(slug='builder-page')
        self.assertEqual(page.builder_layout[1]['type'], 'cards')
        self.assertEqual(page.theme_primary, '#6d28d9')
        public_page = self.client.get(reverse('website-page', args=[page.slug]))
        self.assertEqual(public_page.status_code, 200)
        self.assertContains(public_page, 'Built with the website builder')

        form_response = self.client.post(
            reverse('management_portal:form-builder-add'),
            {
                'title': 'Contact Builder',
                'slug': 'contact-builder',
                'description': 'Send us a message.',
                'submit_label': 'Send',
                'field_label': ['Name', 'Email'],
                'field_type': ['text', 'email'],
                'field_placeholder': ['Your name', 'you@example.com'],
                'field_choices': ['', ''],
                'field_required': ['0', '1'],
                'builder_layout': '[{"type":"form"},{"type":"submit"}]',
                'theme_primary': '#166534',
                'theme_accent': '#84cc16',
                'theme_background': '#f7fee7',
                'is_published': 'on',
            },
        )
        self.assertEqual(form_response.status_code, 302)
        website_form = WebsiteForm.objects.get(slug='contact-builder')
        self.assertEqual(website_form.fields.count(), 2)
        self.assertRedirects(
            form_response,
            reverse('management_portal:form-builder-edit', args=[website_form.pk]),
            fetch_redirect_response=False,
        )

        public_response = self.client.post(
            reverse('website-form', args=[website_form.slug]),
            {'Name': 'Test Person', 'Email': 'test@example.com'},
        )
        self.assertEqual(public_response.status_code, 200)
        self.assertContains(public_response, website_form.success_message)
        self.assertTrue(FormSubmission.objects.filter(form=website_form).exists())

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_public_form_rejects_choices_outside_dropdown_options(self):
        website_form = WebsiteForm.objects.create(
            title='Topic selection',
            slug='topic-selection',
            is_published=True,
        )
        WebsiteFormField.objects.create(
            form=website_form,
            label='Topic',
            field_type='select',
            choices='Python\nR',
            required=True,
        )

        invalid_response = self.client.post(
            reverse('website-form', args=[website_form.slug]),
            {'Topic': 'Go'},
        )
        self.assertEqual(invalid_response.status_code, 200)
        self.assertFalse(FormSubmission.objects.filter(form=website_form).exists())

        valid_response = self.client.post(
            reverse('website-form', args=[website_form.slug]),
            {'Topic': 'Python'},
        )
        self.assertEqual(valid_response.status_code, 200)
        self.assertTrue(FormSubmission.objects.filter(form=website_form, data={'Topic': 'Python'}).exists())

    @override_settings(STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    })
    def test_form_code_mode_saves_custom_code_and_preserves_submission_fields(self):
        website_form = WebsiteForm.objects.create(
            title='Code-built contact form',
            slug='code-built-contact-form',
            description='Keep this existing form configuration.',
            submit_label='Send message',
        )
        WebsiteFormField.objects.create(
            form=website_form,
            label='Name',
            field_type='text',
            required=True,
        )

        editor_response = self.client.get(
            reverse('management_portal:form-builder-edit', args=[website_form.pk]),
        )
        self.assertEqual(editor_response.status_code, 200)
        self.assertContains(editor_response, 'id="form-code-editor"')
        self.assertContains(editor_response, 'id="form-inline-preview"')
        self.assertContains(editor_response, 'data-form-edit-mode="code"')
        builder_response = self.client.get(reverse('management_portal:website-builder'))
        self.assertContains(
            builder_response,
            f'href="{reverse("management_portal:form-builder-edit", args=[website_form.pk])}#form-code-editor"',
        )

        response = self.client.post(
            reverse('management_portal:form-builder-edit', args=[website_form.pk]),
            {
                'code_mode': '1',
                'custom_html': (
                    '<section class="form-intro"><h1>Get in touch</h1>'
                    '<div data-form-fields="true"></div></section>'
                    '<script>alert("unsafe")</script>'
                ),
                'custom_css': (
                    '.form-intro { color: #123456; '
                    'background: url(https://example.com/image.png); }'
                ),
                'publish_now': '1',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].endswith('#form-code-editor'))
        website_form.refresh_from_db()
        self.assertTrue(website_form.code_mode)
        self.assertTrue(website_form.is_published)
        self.assertEqual(website_form.title, 'Code-built contact form')
        self.assertEqual(website_form.description, 'Keep this existing form configuration.')
        self.assertEqual(website_form.submit_label, 'Send message')
        self.assertEqual(website_form.fields.count(), 1)

        public_response = self.client.get(reverse('website-form', args=[website_form.slug]))
        self.assertEqual(public_response.status_code, 200)
        self.assertContains(public_response, 'Get in touch')
        self.assertContains(public_response, 'name="Name"')
        self.assertContains(public_response, 'form-code-content .form-intro')
        self.assertNotContains(public_response, '<script>alert("unsafe")</script>')
        self.assertNotContains(public_response, 'alert("unsafe")')
        self.assertNotContains(public_response, 'url(https://example.com/image.png)')

        submission_response = self.client.post(
            reverse('website-form', args=[website_form.slug]),
            {'Name': 'Ada Lovelace'},
        )
        self.assertEqual(submission_response.status_code, 200)
        self.assertTrue(
            FormSubmission.objects.filter(form=website_form, data={'Name': 'Ada Lovelace'}).exists(),
        )

class GmailEmailBackendTests(TestCase):
    @override_settings(
        GMAIL_OAUTH_CLIENT_ID='client-id',
        GMAIL_OAUTH_CLIENT_SECRET='client-secret',
        GMAIL_TOKEN_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=',
        DEFAULT_FROM_EMAIL='PyData Kampala <noreply@example.com>',
    )
    @patch('website.email_backend.urlopen')
    def test_email_is_sent_through_gmail_api(self, mock_urlopen):
        GmailAccountConnection.objects.create(
            pk=1,
            email='events@example.com',
            encrypted_refresh_token=encrypt_refresh_token('refresh-token-value'),
        )

        def response(payload):
            context = MagicMock()
            context.__enter__.return_value.read.return_value = json.dumps(payload).encode('utf-8')
            context.__exit__.return_value = False
            return context

        mock_urlopen.side_effect = [response({'access_token': 'access-token'}), response({})]
        message = EmailMessage(
            'Ticket confirmation',
            'Your ticket is confirmed.',
            'ignored@example.com',
            ['attendee@example.com'],
        )

        sent = GmailAPIEmailBackend().send_messages([message])

        self.assertEqual(sent, 1)
        gmail_request = mock_urlopen.call_args_list[1].args[0]
        self.assertEqual(
            gmail_request.full_url,
            'https://gmail.googleapis.com/gmail/v1/users/me/messages/send',
        )
        raw_message = json.loads(gmail_request.data)['raw']
        decoded_message = base64.urlsafe_b64decode(raw_message + '=' * (-len(raw_message) % 4))
        self.assertIn(b'Subject: Ticket confirmation', decoded_message)
        self.assertIn(b'From: PyData Kampala <events@example.com>', decoded_message)
        self.assertIn(b'attendee@example.com', decoded_message)


class AttendanceAdminTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.admin = get_user_model().objects.create_superuser(
            username='attendance-admin',
            email='attendance@example.com',
            password='test-password',
        )
        self.event = Event.objects.create(
            title='Attendance test event',
            slug='attendance-test-event',
            summary='A test event.',
            start_date=timezone.localdate() + timedelta(days=2),
            is_published=True,
        )
        self.rsvp = RSVP.objects.create(
            event=self.event,
            full_name='Attendance Participant',
            email='participant@example.com',
            status='registered',
        )
        self.client.force_login(self.admin)

    def test_attendance_page_searches_and_records_attendance(self):
        response = self.client.get(reverse('admin-attendance'), {'q': 'Attendance Participant'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Attendance Participant')

        response = self.client.post(
            reverse('admin-attendance'),
            {'action': 'check_in', 'rsvp_ids': [str(self.rsvp.pk)]},
        )
        self.assertEqual(response.status_code, 302)
        attendance = Attendance.objects.get(rsvp=self.rsvp)
        self.assertEqual(attendance.status, Attendance.STATUS_ATTENDED)
        self.assertIsNotNone(attendance.checked_in_at)
        self.assertEqual(attendance.recorded_by, self.admin)

        duplicate_count = Attendance.objects.filter(rsvp=self.rsvp, event=self.event).count()
        self.assertEqual(duplicate_count, 1)

    def test_attendance_csv_export(self):
        response = self.client.get(reverse('admin-attendance'), {'export': 'csv'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn(b'Full Name', response.content)


class HomePageTests(TestCase):
    def test_home_page_renders(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'PyData Kampala')
        self.assertContains(response, 'images/pydata-wordmark.png')
        self.assertContains(response, 'A community for developers and users of')
        self.assertContains(response, 'images/pydata.png')
        self.assertContains(response, 'alt="PyData logo"')
        self.assertContains(response, 'images/r-logo.png')
        self.assertContains(response, 'R Project logo')
        self.assertContains(response, 'images/meetup-icon.svg')
        self.assertContains(response, 'Meetup calendar and people icon')
        self.assertContains(response, 'images/open-source-icon.svg')
        self.assertContains(response, 'Open-source code collaboration icon')
        self.assertNotContains(response, 'What brings us together')
        self.assertNotContains(response, 'eyebrow-blue">Meet, learn, contribute</p>')
        self.assertNotContains(response, 'Your next step')
        self.assertContains(response, 'One community.')
        self.assertContains(response, 'Many ways to grow.')
        self.assertContains(response, 'R Hangouts &amp; Community Support')
        self.assertContains(response, 'Monthly Meetups')
        self.assertContains(response, 'Open-Source &amp; Local Projects')
        for page_name in ('r-community', 'meetups', 'open-source'):
            with self.subTest(page=page_name):
                self.assertContains(response, f'href="{reverse(page_name)}"')
        self.assertContains(response, 'Upcoming')
        self.assertContains(response, 'community events.')

    def test_home_page_lists_all_active_sponsors(self):
        Sponsor.objects.create(
            name='Homepage Sponsor',
            is_community_sponsor=True,
            show_on_homepage=True,
        )
        Sponsor.objects.create(name='Event-only Sponsor')
        Sponsor.objects.create(
            name='Inactive Sponsor',
            is_community_sponsor=True,
            is_active=False,
            show_on_homepage=True,
        )

        response = self.client.get(reverse('home'))

        self.assertContains(response, 'Community sponsors')
        self.assertContains(response, 'Homepage Sponsor')
        self.assertContains(response, 'Event-only Sponsor')
        self.assertNotContains(response, 'Inactive Sponsor')

    def test_community_page_lists_active_community_page_sponsors_only(self):
        Sponsor.objects.create(name='Community Page Sponsor', show_on_community_page=True)
        Sponsor.objects.create(name='Homepage-only Sponsor', show_on_homepage=True)

        response = self.client.get(reverse('community'))

        self.assertContains(response, 'Community sponsors')
        self.assertContains(response, 'Community Page Sponsor')
        self.assertNotContains(response, 'Homepage-only Sponsor')

    def test_homepage_event_and_join_sections_are_ordered_and_reveal_enabled(self):
        Sponsor.objects.create(name='Homepage Sponsor', show_on_homepage=True)

        response = self.client.get(reverse('home'))
        content = response.content.decode()
        section_positions = [
            content.index('id="upcoming-events"'),
            content.index('id="join"'),
            content.index('class="community-sponsors scroll-reveal-section"'),
        ]

        self.assertEqual(section_positions, sorted(section_positions))
        self.assertContains(response, 'class="events-section join-section scroll-reveal-section"')
        self.assertGreater(content.index('id="events"'), content.index('id="join"'))
        self.assertContains(response, 'Explore ways to participate')

    def test_home_page_lists_published_upcoming_events(self):
        Event.objects.create(
            title='Community data workshop',
            slug='community-data-workshop',
            summary='A practical community workshop.',
            start_date=timezone.localdate() + timedelta(days=7),
            location='Kampala',
            is_published=True,
        )
        for title, category in (
            ('R community session', Event.CATEGORY_R_COMMUNITY),
            ('Open source project night', Event.CATEGORY_OPEN_SOURCE),
            ('Weekly Python hangout', Event.CATEGORY_WEEKLY_HANGOUT),
            ('Data conference', Event.CATEGORY_CONFERENCE),
        ):
            Event.objects.create(
                title=title,
                summary='A community event.',
                category=category,
                start_date=timezone.localdate() + timedelta(days=10),
                is_published=True,
            )
        Event.objects.create(
            title='Past community meetup',
            slug='past-community-meetup',
            summary='A past community meetup.',
            start_date=timezone.localdate() - timedelta(days=1),
            location='Kampala',
            is_published=True,
        )

        response = self.client.get(reverse('home'))

        self.assertContains(response, 'Community data workshop')
        self.assertContains(response, 'R community session')
        self.assertContains(response, 'Open source project night')
        self.assertContains(response, 'Weekly Python hangout')
        self.assertContains(response, 'Data conference')
        self.assertContains(response, 'Past community meetup')
        self.assertContains(response, 'past-community-meetup/recap/')

    def test_home_page_uses_expected_template(self):
        response = self.client.get(reverse('home'))

        self.assertTemplateUsed(response, 'home.html')

    def test_primary_navigation_links_to_pages(self):
        response = self.client.get(reverse('home'))

        self.assertContains(response, '<details class="nav-dropdown">')
        self.assertContains(response, 'nav-dropdown-menu-intro')
        self.assertContains(response, 'nav-dropdown-menu-links')
        self.assertContains(response, 'Community hub')
        self.assertContains(response, 'R community')
        self.assertContains(response, 'Open source')
        for page_name in ('about', 'community', 'events', 'resources', 'join'):
            with self.subTest(page=page_name):
                self.assertContains(response, f'href="{reverse(page_name)}"')


class ContentPageTests(TestCase):
    def test_about_page_includes_supplied_pydata_information(self):
        response = self.client.get(reverse('about'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<section class="page-hero about-page-hero">')
        self.assertContains(response, '<h1>Welcome</h1>')
        self.assertContains(response, 'PyData Kampala brings together people who work with or are curious about data, Python, and open source.')
        self.assertContains(response, 'We welcome attendees with wide varieties of experiences, expertise, and backgrounds to join us.')
        self.assertContains(response, 'PyData is an educational program of NumFOCUS')
        self.assertContains(response, 'Python, Julia, and R.')
        self.assertContains(response, 'community-driven conference')
        self.assertContains(response, 'class="page-home-link page-home-link-icon"')
        self.assertContains(response, 'aria-label="PyData Kampala home"')
        self.assertContains(response, 'Help our events run smoothly')
        self.assertContains(response, 'about-community-volunteer-card')
        self.assertContains(response, 'images/pydata-kampala-community.png')
        self.assertContains(response, 'alt="PyData Kampala attendees gathered at a community event"')
        self.assertContains(response, 'Read the PyData Code of Conduct')
        self.assertContains(response, 'Open the reporting form')
        self.assertContains(response, 'Learn about NumFOCUS')
        self.assertNotContains(response, '01 / VOLUNTEER')
        self.assertNotContains(response, '02 / CODE OF CONDUCT')
        self.assertNotContains(response, '03 / INCLUSION')
        self.assertNotContains(response, '04 / NUMFOCUS')
        self.assertContains(response, 'about-community-support-icon')
        self.assertNotContains(response, 'about-community-support-numfocus-card')
        self.assertContains(response, 'class="about-numfocus-row"')
        self.assertContains(response, 'alt="NumFOCUS logo"')
        self.assertContains(response, '/media/sponsor-logos/logo_numfocus.png')
        self.assertNotContains(response, 'class="page-callout"')
        self.assertNotContains(response, 'class="page-sections"')

    def test_community_page_includes_impact_section(self):
        response = self.client.get(reverse('community'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="community-impact-title"')
        self.assertContains(response, 'Turn shared knowledge into local action.')
        self.assertContains(response, 'Explore local questions')
        self.assertContains(response, f'href="{reverse("open-source")}"')

    def test_content_pages_render(self):
        pages = {
            'about': 'Welcome',
            'community': 'A community grows when everyone can contribute.',
            'resources': 'Tools and ideas are better when knowledge is shared.',
            'join': 'Learn, share, and grow with PyData Kampala.',
            'meetups': 'Fresh ideas and shared learning, every month.',
        }

        for page_name, heading in pages.items():
            with self.subTest(page=page_name):
                response = self.client.get(reverse(page_name))

                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, 'content_page.html')
                self.assertContains(response, heading)

    def test_open_source_page_shows_under_development_content(self):
        Event.objects.create(
            title='Open source contribution workshop',
            summary='Work on local projects together.',
            category=Event.CATEGORY_OPEN_SOURCE,
            start_date=timezone.localdate() + timedelta(days=10),
            is_published=True,
        )
        Event.objects.create(
            title='R community session',
            summary='An R-focused event.',
            category=Event.CATEGORY_R_COMMUNITY,
            start_date=timezone.localdate() + timedelta(days=12),
            is_published=True,
        )
        response = self.client.get(reverse('open-source'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Under development')
        self.assertContains(response, 'A new home for local open-source work is taking shape.')
        self.assertContains(response, 'What we’re working on')
        self.assertContains(response, f'href="{reverse("join")}"')
        self.assertContains(response, f'href="{reverse("meetups")}"')
        self.assertNotContains(response, 'Contribute to R packages')
        self.assertContains(response, 'Open source contribution workshop')
        self.assertNotContains(response, 'R community session')

    def test_previous_event_slider_is_on_homepage_not_community_page(self):
        today = timezone.localdate()
        past_event = Event.objects.create(
            title='Community archive event',
            slug='community-archive-event',
            summary='A published past community session.',
            start_date=today - timedelta(days=3),
            is_published=True,
        )
        Event.objects.create(
            title='Unpublished archive event',
            slug='unpublished-archive-event',
            summary='A draft event.',
            start_date=today - timedelta(days=2),
            is_published=False,
        )
        Event.objects.create(
            title='Upcoming archive event',
            slug='upcoming-archive-event',
            summary='A future event.',
            start_date=today + timedelta(days=3),
            is_published=True,
        )

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Previous events')
        self.assertContains(
            response,
            f'href="{reverse("event-recap", args=[past_event.slug])}"',
        )
        self.assertContains(response, past_event.title)
        self.assertNotContains(response, 'Unpublished archive event')
        self.assertNotContains(response, 'Upcoming archive event')
        content = response.content.decode()
        upcoming_section = content.index('id="upcoming-events"')
        slider_section = content.index('class="community-event-slider"')
        join_section = content.index('id="join"')
        self.assertLess(upcoming_section, slider_section)
        self.assertLess(content.index('Explore all events'), slider_section)
        self.assertLess(slider_section, join_section)
        community_response = self.client.get(reverse('community'))
        self.assertNotContains(community_response, 'community-event-slider')

    def test_join_page_offers_real_ways_to_participate(self):
        response = self.client.get(reverse('join'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Learn, share, and grow with PyData Kampala.')
        self.assertContains(response, 'aria-label="PyData Kampala home"')
        self.assertContains(response, 'class="join-button join-button-primary"')
        self.assertContains(response, 'Join us on Meetup')
        self.assertContains(response, 'There’s more than one way to get involved.')
        self.assertContains(response, f'href="{reverse("meetups")}"')
        self.assertContains(response, f'href="{reverse("submit-proposal")}"')
        self.assertContains(response, f'href="{reverse("open-source")}"')
        self.assertContains(response, f'href="{reverse("community")}"')
        self.assertContains(response, f'href="{reverse("volunteer")}"')
        self.assertContains(response, 'Participate as a volunteer')
        self.assertContains(response, 'Find PyData Kampala on Meetup')

    def test_volunteer_form_creates_submission(self):
        response = self.client.post(reverse('volunteer'), {
            'full_name': 'Volunteer Tester',
            'email': 'volunteer@example.com',
            'phone': '+256700000000',
            'organization': 'Community Group',
            'interests': 'Events and outreach',
            'skills': 'Planning and community facilitation',
            'availability': 'Weekend afternoons',
            'message': 'Ready to help.',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Volunteer application submitted')
        self.assertTrue(VolunteerSubmission.objects.filter(
            full_name='Volunteer Tester',
            email='volunteer@example.com',
            status=VolunteerSubmission.STATUS_NEW,
        ).exists())

    @override_settings(MEETUP_API_TOKEN='')
    def test_meetups_page_links_to_group_when_api_token_is_not_configured(self):
        response = self.client.get(reverse('meetups'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Upcoming meetups')
        self.assertContains(response, 'Our live event feed is not configured yet.')
        self.assertContains(response, 'https://www.meetup.com/pydata-kampala/events/')

    @override_settings(MEETUP_API_TOKEN='test-token', MEETUP_GROUP_URLNAME='pydata-kampala')
    @patch(
        'website.meetup.urlopen',
        return_value=BytesIO(
            b'{"data":{"groupByUrlname":{"events":{"edges":[{"node":{"title":"Applied Data Night",'
            b'"eventUrl":"https://www.meetup.com/pydata-kampala/events/123/",'
            b'"dateTime":"2027-01-20T18:00:00+03:00","description":"Talks and demos."}}]}}}}'
        ),
    )
    def test_meetups_page_lists_api_events(self, mock_urlopen):
        response = self.client.get(reverse('meetups'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Applied Data Night')
        self.assertContains(response, 'Talks and demos.')
        self.assertContains(response, 'https://www.meetup.com/pydata-kampala/events/123/')
        request = mock_urlopen.call_args[0][0]
        self.assertEqual(request.headers['Authorization'], 'Bearer test-token')

    def test_r_community_page_uses_hangout_design(self):
        Event.objects.create(
            title='R data exploration hangout',
            summary='Explore datasets with R.',
            category=Event.CATEGORY_R_COMMUNITY,
            topics='R, data visualization',
            start_date=timezone.localdate() + timedelta(days=14),
            is_published=True,
        )
        Event.objects.create(
            title='Monthly Python meetup',
            summary='Share Python projects.',
            category=Event.CATEGORY_MEETUP,
            start_date=timezone.localdate() + timedelta(days=21),
            is_published=True,
        )
        response = self.client.get(reverse('r-community'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'r_community.html')
        self.assertContains(response, '<title>R Hangouts | PyData Kampala</title>')
        self.assertContains(response, 'PYDATA KAMPALA · R HANGOUTS')
        self.assertNotContains(response, 'EVERY THURSDAY')
        self.assertNotContains(response, 'A welcoming weekly meet-up')
        self.assertContains(response, 'Explore, learn and build with R')
        self.assertContains(response, 'Statistics &amp; modelling')
        self.assertContains(response, 'Build &amp; create')
        self.assertContains(response, 'Learn together')
        self.assertContains(response, 'Let’s talk R.')
        self.assertContains(response, 'Upcoming R Community Events')
        self.assertContains(response, 'css/r-community.css')
        self.assertContains(response, 'R data exploration hangout')
        self.assertNotContains(response, 'Monthly Python meetup')
        self.assertContains(response, 'images/r-logo.png')
        self.assertContains(response, 'alt="R Project logo"')
        self.assertContains(response, 'R HANGOUTS · KAMPALA, UGANDA')
        self.assertNotContains(response, 'cdn.tailwindcss.com')
        self.assertNotContains(response, 'unpkg.com/lucide')
        self.assertContains(response, 'Explore data')
        self.assertContains(response, 'Statistics &amp; modelling')
        self.assertContains(response, 'Build &amp; create')
        self.assertContains(response, 'Learn together')
