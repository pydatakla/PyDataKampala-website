from .models import Page, SiteConfiguration


def site_navigation(request):
    pages = Page.objects.filter(is_published=True, show_in_navigation=True).order_by('navigation_order', 'title')
    return {
        'site_navigation': pages,
        'site_configuration': SiteConfiguration.objects.filter(pk=1).first(),
    }