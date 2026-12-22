from django.test import TestCase
from django.urls import reverse


class HomePageTests(TestCase):
    def test_home_page_renders(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'PyData Kampala')
        self.assertContains(response, 'Better data work starts')
        self.assertContains(response, 'images/pydata.png')
        self.assertContains(response, 'alt="PyData logo"')
        self.assertContains(response, 'What brings us together')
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
        }

        for page_name, heading in pages.items():
            with self.subTest(page=page_name):
                response = self.client.get(reverse(page_name))

                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, 'content_page.html')
                self.assertContains(response, heading)
