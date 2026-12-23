from .models import Page


def site_navigation(request):
    pages = Page.objects.filter(is_published=True, show_in_navigation=True).order_by('navigation_order', 'title')
    return {'site_navigation': pages}