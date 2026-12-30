"""Public web pages: /privacy, /terms and /support.

The App Store and Google Play ask for links that open in a browser. The legal
text is the same Page the app shows, so an edit in the admin panel reaches both.
"""

from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_safe

from .models import Faq, Page


def sections(text):
    """Page text as the app reads it: blank lines separate blocks, "# " is a
    heading and "- " a list item."""
    blocks = []
    for chunk in text.replace('\r\n', '\n').split('\n\n'):
        lines = [line.strip() for line in chunk.split('\n') if line.strip()]
        paragraph, items = [], []

        def close():
            if paragraph:
                blocks.append({'kind': 'text', 'text': ' '.join(paragraph)})
                paragraph.clear()
            if items:
                blocks.append({'kind': 'list', 'items': list(items)})
                items.clear()

        for line in lines:
            if line.startswith('# '):
                close()
                blocks.append({'kind': 'heading', 'text': line[2:]})
            elif line.startswith('- '):
                if paragraph:
                    close()
                items.append(line[2:])
            else:
                if items:
                    close()
                paragraph.append(line)
        close()
    return blocks


@require_safe
def legal(request, slug):
    page = Page.objects.filter(slug=slug).first()
    if page is None:
        raise Http404('Page not found.')
    return render(request, 'web/page.html', {
        'title': page.title,
        'updated': page.updated_at,
        'blocks': sections(page.body),
    })


@require_safe
def support(request):
    return render(request, 'web/support.html', {
        'title': 'Support · Ayuda',
        'email': settings.SUPPORT_EMAIL,
        'faqs': Faq.objects.filter(is_active=True),
    })
