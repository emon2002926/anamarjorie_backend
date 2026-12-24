"""Mobile API — public content (regions, pages, FAQs, plans)."""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny

from billing.plans import OFFERED, PLANS
from common.responses import ok
from common.images import image_fields

from .language import localized, request_language
from .models import Faq, Page, Region


@api_view(['GET'])
@permission_classes([AllowAny])
def regions(request):
    language = request_language(request)
    data = [
        # `name` never changes (apps match on it); `display_name` is for the screen.
        {'id': r.id, 'name': r.name, 'display_name': localized(r, 'name', language), 'slug': r.slug, **image_fields(request, r.cover_image, 'image')}
        for r in Region.objects.filter(is_active=True)
    ]
    return ok(data)


@api_view(['GET'])
@permission_classes([AllowAny])
def page(request, slug):
    item = Page.objects.filter(slug=slug).first()
    if item is None:
        raise NotFound('Page not found.')
    return ok({
        'slug': item.slug,
        'title': item.title,
        'body': item.body,
        'updated_at': item.updated_at.isoformat(),
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def faqs(request):
    language = request_language(request)
    data = [
        # Both or neither, so a question never comes with an answer in another language.
        {'id': f.id, 'question': localized(f, 'question', language), 'answer': localized(f, 'answer', language)}
        if f.question_es.strip() and f.answer_es.strip()
        else {'id': f.id, 'question': f.question, 'answer': f.answer}
        for f in Faq.objects.filter(is_active=True)
    ]
    return ok(data)


@api_view(['GET'])
@permission_classes([AllowAny])
def plans(request):
    return ok([PLANS[plan] for plan in OFFERED])
