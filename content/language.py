"""App language of a request ('en' / 'es'), sent by the mobile app in Accept-Language."""

from .models import DEFAULT_LANGUAGE, LANGUAGES

SUPPORTED_LANGUAGES = {code for code, _ in LANGUAGES}


def normalize_language(value, default=DEFAULT_LANGUAGE):
    """'es-MX,es;q=0.9' → 'es'. Unknown or missing values give [default]."""
    code = str(value or '').split(',')[0].split(';')[0].strip().lower()[:2]
    return code if code in SUPPORTED_LANGUAGES else default


def request_language(request):
    if request is None:
        return DEFAULT_LANGUAGE
    return normalize_language(request.headers.get('Accept-Language'))
