import re

from django import template
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

from .custom_page_code import sanitize_form_html


register = template.Library()
FORM_FIELDS_MARKER = re.compile(
    r'(<div\b[^>]*\bdata-form-fields="true"[^>]*>)\s*(</div>)',
    re.IGNORECASE,
)


@register.simple_tag
def render_form_code(custom_html, form_fields, submit_label, form_preview=False):
    cleaned_html = str(sanitize_form_html(custom_html))
    fields_html = render_to_string('partials/website_form_fields.html', {
        'form_fields': form_fields,
        'submit_label': submit_label,
        'form_preview': form_preview,
    })
    marker_match = FORM_FIELDS_MARKER.search(cleaned_html)
    if marker_match:
        rendered_html = FORM_FIELDS_MARKER.sub(
            lambda match: f'{match.group(1)}{fields_html}{match.group(2)}',
            cleaned_html,
            count=1,
        )
        rendered_html = FORM_FIELDS_MARKER.sub('', rendered_html)
    else:
        rendered_html = f'{cleaned_html}{fields_html}'
    return mark_safe(rendered_html)
