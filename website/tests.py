from django.test import TestCase
from django.urls import reverse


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
            'events': 'Good things happen when we get together.',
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
