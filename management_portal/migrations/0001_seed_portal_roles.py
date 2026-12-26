from django.conf import settings
from django.db import migrations


def create_portal_roles(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    database = schema_editor.connection.alias
    for role_name in ('Events Manager', 'Community Volunteer'):
        Group.objects.using(database).get_or_create(name=role_name)


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('website', '0018_meetup_account_connection'),
    ]

    operations = [
        migrations.RunPython(create_portal_roles, migrations.RunPython.noop),
    ]
