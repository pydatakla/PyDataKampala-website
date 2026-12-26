from django.db import migrations
from django.utils import timezone
import datetime


def seed_pages(apps, schema_editor):
    Page = apps.get_model('website', 'Page')
    PageSection = apps.get_model('website', 'PageSection')
    Event = apps.get_model('website', 'Event')

    pages = [
        ('community', 'Community', 'People make PyData', 'A community grows when everyone can contribute.',
         'Students, practitioners, researchers, and curious learners come together around Python, data, and open-source ideas.',
         'A place for you', 'Different backgrounds. Shared curiosity.',
         'Bring your curiosity and find your place here.', 'Get involved', 'join'),
        ('about', 'About', 'About PyData Kampala', 'A welcoming home for data and Python in Kampala.',
         'PyData Kampala brings together people who work with or are curious about data, Python, and open source.',
         'Our approach', 'A community shaped by sharing.',
         'Curious about the people who make up this community?', 'Meet the community', 'community'),
        ('resources', 'Explore PyData', 'Explore the ecosystem', 'Tools and ideas are better when knowledge is shared.',
         'PyData connects people exploring Python, data science, and open-source software.',
         'Topics we explore', 'A broad toolkit for working with data.',
         'Want to explore these topics with others?', 'See events', 'events'),
        ('join', 'Get involved', 'Your next step', 'Bring your curiosity. Help shape the community.',
         'There are many ways to take part in PyData Kampala.',
         'Start where you are', 'A few ways to get involved.',
         'Start by finding an event that interests you.', 'Explore events', 'events'),
    ]

    for slug, title, eyebrow, heading, intro, section_label, section_heading, callout_heading, action_label, action_route in pages:
        page, _ = Page.objects.update_or_create(
            slug=slug,
            defaults={
                'title': title,
                'eyebrow': eyebrow,
                'heading': heading,
                'intro': intro,
                'section_label': section_label,
                'section_heading': section_heading,
                'callout_heading': callout_heading,
                'action_label': action_label,
                'action_route': action_route,
                'navigation_label': title,
                'navigation_order': 20,
                'show_in_navigation': True,
                'navigation_cta': slug == 'join',
                'is_published': True,
            },
        )
        if not page.sections.exists():
            PageSection.objects.create(page=page, title='Learn together', description='Join approachable talks and hands-on workshops led by community members.', position=1)
            PageSection.objects.create(page=page, title='Share experience', description='Present a project, exchange ideas, and connect with peers across the ecosystem.', position=2)
            PageSection.objects.create(page=page, title='Build openly', description='Collaborate on open knowledge and useful tools for our community.', position=3)

    if not Event.objects.filter(slug='community-hangout').exists():
        Event.objects.create(
            title='PyData Kampala Community Hangout',
            slug='community-hangout',
            category='DATA SCIENCE HANGOUT',
            summary='Meet fellow data practitioners and share what you are working on.',
            description='Join the PyData Kampala community for talks, conversation, and practical networking.',
            start_date=timezone.localdate() + datetime.timedelta(days=14),
            start_time=datetime.time(18, 0),
            location='Kampala, Uganda',
            is_published=True,
        )


def remove_seed(apps, schema_editor):
    Page = apps.get_model('website', 'Page')
    Event = apps.get_model('website', 'Event')
    Page.objects.filter(slug__in=['community', 'about', 'resources', 'join']).delete()
    Event.objects.filter(slug='community-hangout').delete()


class Migration(migrations.Migration):
    dependencies = [('website', '0002_alter_rsvp_options_and_more')]

    operations = [
        migrations.RunPython(seed_pages, remove_seed),
    ]
