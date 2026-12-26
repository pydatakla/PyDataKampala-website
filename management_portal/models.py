from django.conf import settings
from django.db import models


class PortalAccessProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='portal_access_profile',
    )
    must_change_password = models.BooleanField(default=False)
    temporary_password_used = models.BooleanField(default=False)

    def __str__(self):
        return f'Portal access for {self.user}'
