from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.core import mail
from django.test import override_settings
from datetime import timedelta

from .models import Attendance, Event, RSVP


class EventsPageTests(TestCase):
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
            is_published=True,
        )

        response = self.client.post(
            reverse('event-detail', args=[event.slug]),
            {
                'full_name': 'Test Attendee',
                'email': 'attendee@example.com',
                'organization': 'PyData',
                'message': '',
            },
        )

        self.assertEqual(response.status_code, 302)
        rsvp = RSVP.objects.get(email='attendee@example.com')
        redirect_response = self.client.get(response.url)
        self.assertContains(redirect_response, 'You’re on the list!')
        self.assertContains(redirect_response, f'PDK-{rsvp.pk:05d}')
        self.assertContains(redirect_response, 'Ticket emailed to')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Ticket', mail.outbox[0].subject)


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

    def test_management_routes_render(self):
        for name in ('dashboard', 'events', 'attendance'):
            with self.subTest(name=name):
                response = self.client.get(reverse(f'management_portal:{name}'))
                self.assertEqual(response.status_code, 200)

    def test_event_create_route(self):
        response = self.client.post(
            reverse('management_portal:event-add'),
            {
                'title': 'Created through management',
                'slug': 'created-through-management',
                'category': 'DATA SCIENCE HANGOUT',
                'summary': 'A new management event.',
                'start_date': timezone.localdate() + timedelta(days=10),
                'is_published': True,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Event.objects.filter(slug='created-through-management').exists())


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
        self.assertContains(response, 'Better data work starts')
        self.assertContains(response, 'images/pydata.png')
        self.assertContains(response, 'alt="PyData logo"')
        self.assertContains(response, 'images/r-logo.png')
        self.assertContains(response, 'R Project logo')
        self.assertContains(response, 'images/meetup-icon.svg')
        self.assertContains(response, 'Meetup calendar and people icon')
        self.assertContains(response, 'images/open-source-icon.svg')
        self.assertContains(response, 'Open-source code collaboration icon')
        self.assertContains(response, 'What brings us together')
        self.assertContains(response, 'One community.')
        self.assertContains(response, 'Many ways to grow.')
        self.assertContains(response, '01 / R USERS COMMUNITY')
        self.assertContains(response, 'R Hangouts &amp; Community Support')
        self.assertContains(response, '02 / EXPLORE')
        self.assertContains(response, 'Monthly Meetups')
        self.assertContains(response, '03 / COLLABORATE')
        self.assertContains(response, 'Open-Source &amp; Local Projects')
        for page_name in ('r-community', 'meetups', 'open-source'):
            with self.subTest(page=page_name):
                self.assertContains(response, f'href="{reverse(page_name)}"')
        self.assertContains(response, 'Explore the ecosystem')

    def test_home_page_uses_expected_template(self):
        response = self.client.get(reverse('home'))

        self.assertTemplateUsed(response, 'home.html')

    def test_primary_navigation_links_to_pages(self):
        response = self.client.get(reverse('home'))

        for page_name in ('about', 'community', 'events', 'resources', 'join'):
            with self.subTest(page=page_name):
                self.assertContains(response, f'href="{reverse(page_name)}"')


class ContentPageTests(TestCase):
    def test_content_pages_render(self):
        pages = {
            'about': 'A welcoming home for data and Python in Kampala.',
            'community': 'A community grows when everyone can contribute.',
            'resources': 'Tools and ideas are better when knowledge is shared.',
            'join': 'Bring your curiosity. Help shape the community.',
            'meetups': 'Fresh ideas and shared learning, every month.',
            'open-source': 'Use open tools to work on locally meaningful challenges.',
        }

        for page_name, heading in pages.items():
            with self.subTest(page=page_name):
                response = self.client.get(reverse(page_name))

                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, 'content_page.html')
                self.assertContains(response, heading)

    def test_r_community_page_uses_hangout_design(self):
        response = self.client.get(reverse('r-community'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'r_community.html')
        self.assertContains(response, '<title>R Hangouts | PyData Kampala</title>')
        self.assertContains(response, 'PYDATA KAMPALA · R HANGOUTS')
        self.assertContains(response, 'EVERY THURSDAY')
        self.assertContains(response, 'R users, statisticians, and researchers')
        self.assertContains(response, 'Explore, learn and build with R')
        self.assertContains(response, 'Statistics &amp; modelling')
        self.assertContains(response, 'Build &amp; create')
        self.assertContains(response, 'Learn together')
        self.assertContains(response, 'Let’s talk R.')
        self.assertContains(response, 'Upcoming Data Science Hangouts')
        self.assertContains(response, 'css/r-community.css')
        self.assertContains(response, 'Community connection session')
        self.assertContains(response, 'Year-end data hangout')
        self.assertContains(response, 'New year, new data ideas')
        self.assertContains(response, 'images/r-logo.png')
        self.assertContains(response, 'alt="R Project logo"')
        self.assertContains(response, 'R HANGOUTS · KAMPALA, UGANDA')
        self.assertNotContains(response, 'cdn.tailwindcss.com')
        self.assertNotContains(response, 'unpkg.com/lucide')
        self.assertContains(response, 'Explore data')
        self.assertContains(response, 'Statistics &amp; modelling')
        self.assertContains(response, 'Build &amp; create')
        self.assertContains(response, 'Learn together')
