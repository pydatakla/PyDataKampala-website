import re

import bleach
import tinycss2
from django import template
from django.utils.safestring import mark_safe


register = template.Library()

HTML_TAGS = {
    'a', 'abbr', 'article', 'aside', 'b', 'blockquote', 'br', 'caption',
    'code', 'dd', 'del', 'div', 'dl', 'dt', 'em', 'fieldset', 'figcaption',
    'figure', 'footer', 'h1', 'h2', 'h3', 'h4', 'h5', 'header', 'hr', 'i',
    'img', 'label', 'legend', 'li', 'main', 'nav', 'ol', 'p', 'pre', 'q',
    's', 'section', 'small', 'span', 'strong', 'sub', 'sup', 'table', 'tbody',
    'td', 'tfoot', 'th', 'thead', 'tr', 'u', 'ul',
}
GLOBAL_HTML_ATTRIBUTES = {'aria-hidden', 'aria-label', 'class', 'id', 'role', 'title'}
CSS_PROPERTIES = {
    'align-content', 'align-items', 'align-self', 'aspect-ratio', 'background',
    'background-color', 'border', 'border-bottom', 'border-bottom-color',
    'border-bottom-left-radius', 'border-bottom-right-radius', 'border-color',
    'border-left', 'border-left-color', 'border-radius', 'border-right',
    'border-right-color', 'border-style', 'border-top', 'border-top-color',
    'border-top-left-radius', 'border-top-right-radius', 'border-width',
    'box-shadow', 'color', 'column-gap', 'display', 'flex', 'flex-basis',
    'flex-direction', 'flex-grow', 'flex-shrink', 'flex-wrap', 'font-family',
    'font-size', 'font-style', 'font-weight', 'gap', 'grid-template-columns',
    'grid-template-rows', 'height', 'justify-content', 'justify-items',
    'letter-spacing', 'line-height', 'list-style', 'margin', 'margin-bottom',
    'margin-left', 'margin-right', 'margin-top', 'max-height', 'max-width',
    'min-height', 'min-width', 'object-fit', 'object-position', 'opacity',
    'overflow-wrap', 'padding', 'padding-bottom', 'padding-left',
    'padding-right', 'padding-top', 'row-gap', 'text-align', 'text-decoration',
    'text-transform', 'white-space', 'width', 'word-break',
}
CSS_FUNCTIONS = {
    'calc', 'clamp', 'hsl', 'hsla', 'lab', 'lch', 'linear-gradient', 'max',
    'min', 'oklab', 'oklch', 'radial-gradient', 'repeating-linear-gradient',
    'repeating-radial-gradient', 'rgb', 'rgba',
}
SELECTOR_PATTERN = re.compile(r"""^[A-Za-z0-9_\-\s.*#:\[\]="'()+>~|,]+$""")
UNSAFE_FORM_CONTENT_PATTERN = re.compile(
    r'<\s*(script|style|iframe|object)\b[^>]*>.*?<\s*/\s*\1\s*>',
    re.IGNORECASE | re.DOTALL,
)


def _html_attribute_allowed(tag, name, value):
    if name in GLOBAL_HTML_ATTRIBUTES:
        return True
    if tag == 'a' and name == 'href':
        return True
    if tag == 'img' and name in {'alt', 'height', 'loading', 'src', 'width'}:
        return True
    if tag in {'td', 'th'} and name in {'colspan', 'rowspan'}:
        return True
    return tag == 'th' and name == 'scope'


def sanitize_custom_html(value):
    cleaned = bleach.clean(
        str(value or ''),
        tags=HTML_TAGS,
        attributes=_html_attribute_allowed,
        protocols={'http', 'https', 'mailto', 'tel'},
        strip=True,
        strip_comments=True,
    )
    return mark_safe(cleaned)


def sanitize_form_html(value):
    source = UNSAFE_FORM_CONTENT_PATTERN.sub('', str(value or ''))
    cleaned = bleach.clean(
        source,
        tags=HTML_TAGS,
        attributes=lambda tag, name, attribute_value: (
            _html_attribute_allowed(tag, name, attribute_value)
            or (
                tag == 'div'
                and name == 'data-form-fields'
                and attribute_value == 'true'
            )
        ),
        protocols={'http', 'https', 'mailto', 'tel'},
        strip=True,
        strip_comments=True,
    )
    return mark_safe(cleaned)


def _safe_css_tokens(tokens):
    for token in tokens:
        if token.type in {'bad-url', 'error', 'url'}:
            return False
        if token.type == 'function':
            if token.name.lower() not in CSS_FUNCTIONS or not _safe_css_tokens(token.arguments):
                return False
        elif token.type == 'string' and ('<' in token.value or '>' in token.value):
            return False
        elif token.type == 'literal' and token.value in {'<', '>', '{', '}'}:
            return False
        elif token.type == 'block' and not _safe_css_tokens(token.content):
            return False
    return True


def _split_css_selectors(tokens):
    selectors = []
    current = []
    for token in tokens:
        if token.type == 'literal' and token.value == ',':
            selectors.append(tinycss2.serialize(current).strip())
            current = []
        else:
            current.append(token)
    selectors.append(tinycss2.serialize(current).strip())
    return selectors


def _sanitize_css(value, scope):
    safe_rules = []
    rules = tinycss2.parse_stylesheet(
        str(value or ''),
        skip_comments=True,
        skip_whitespace=True,
    )
    for rule in rules:
        if rule.type != 'qualified-rule':
            continue
        selectors = _split_css_selectors(rule.prelude)
        if not selectors or any(
            not selector or not SELECTOR_PATTERN.fullmatch(selector)
            for selector in selectors
        ):
            continue

        declarations = []
        for declaration in tinycss2.parse_declaration_list(
            rule.content,
            skip_comments=True,
            skip_whitespace=True,
        ):
            if declaration.type != 'declaration' or declaration.name.lower() not in CSS_PROPERTIES:
                continue
            if not _safe_css_tokens(declaration.value):
                continue
            css_value = tinycss2.serialize(declaration.value).strip()
            if not css_value or '<' in css_value or '>' in css_value:
                continue
            important = ' !important' if declaration.important else ''
            declarations.append(f'{declaration.name.lower()}: {css_value}{important};')

        if declarations:
            scoped_selectors = ', '.join(f'{scope} {selector}' for selector in selectors)
            safe_rules.append(f'{scoped_selectors} {{{" ".join(declarations)}}}')

    return mark_safe('\n'.join(safe_rules))


def sanitize_custom_css(value):
    return _sanitize_css(value, '.page-custom-code')


def sanitize_form_css(value):
    return _sanitize_css(value, '.form-code-content')


register.filter('sanitize_custom_html', sanitize_custom_html)
register.filter('sanitize_custom_css', sanitize_custom_css)
register.filter('sanitize_form_html', sanitize_form_html)
register.filter('sanitize_form_css', sanitize_form_css)
