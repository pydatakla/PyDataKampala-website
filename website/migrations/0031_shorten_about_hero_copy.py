from django.db import migrations


OLD_HEADING = 'A welcoming home for data and Python in Kampala.'
OLD_INTRO = 'PyData Kampala brings together people who work with or are curious about data, Python, and open source.'
NEW_HEADING = 'Data, Python, and community.'
NEW_INTRO = 'Learn and build with Kampala’s data community.'


def shorten_about_hero(apps, schema_editor):
    Page = apps.get_model('website', 'Page')
    Page.objects.filter(
        slug='about',
        heading=OLD_HEADING,
        intro=OLD_INTRO,
    ).update(heading=NEW_HEADING, intro=NEW_INTRO)


def restore_about_hero(apps, schema_editor):
    Page = apps.get_model('website', 'Page')
    Page.objects.filter(
        slug='about',
        heading=NEW_HEADING,
        intro=NEW_INTRO,
    ).update(heading=OLD_HEADING, intro=OLD_INTRO)


class Migration(migrations.Migration):

    dependencies = [
        ('website', '0030_alter_event_category'),
    ]

    operations = [
        migrations.RunPython(shorten_about_hero, restore_about_hero),
    ]
