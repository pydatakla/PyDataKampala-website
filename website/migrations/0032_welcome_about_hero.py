from django.db import migrations
from django.db.models import Q


ORIGINAL_HEADING = 'A welcoming home for data and Python in Kampala.'
SHORT_HEADING = 'Data, Python, and community.'
ORIGINAL_INTRO = 'PyData Kampala brings together people who work with or are curious about data, Python, and open source.'
PREVIOUS_INTRO = 'Learn and build with Kampala’s data community.'
WELCOME_INTRO = 'PyData Kampala brings together people who work with or are curious about data, Python, and open source.'


def welcome_about_hero(apps, schema_editor):
    Page = apps.get_model('website', 'Page')
    Page.objects.filter(
        Q(slug='about', heading=ORIGINAL_HEADING, intro=ORIGINAL_INTRO)
        | Q(slug='about', heading=SHORT_HEADING, intro=PREVIOUS_INTRO)
    ).update(heading='Welcome', intro=WELCOME_INTRO)


def restore_about_hero(apps, schema_editor):
    Page = apps.get_model('website', 'Page')
    Page.objects.filter(
        slug='about',
        heading='Welcome',
        intro=WELCOME_INTRO,
    ).update(heading='Data, Python, and community.', intro=PREVIOUS_INTRO)


class Migration(migrations.Migration):

    dependencies = [
        ('website', '0031_shorten_about_hero_copy'),
    ]

    operations = [
        migrations.RunPython(welcome_about_hero, restore_about_hero),
    ]
