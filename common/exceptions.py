"""One exception handler for both APIs.

- Mobile API (/api/v1/): {"success": false, "message": "...", "errors": {...}}
  — the shape the Flutter ApiServices reads.
- Admin API (/api/admin/): {"error": "..."} — the shape the admin panel reads.
"""

from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from .i18n import tr


# DRF's own messages with these codes only speak of "this field", so they need the
# field's name in front. Every other message says by itself what is wrong.
_ABOUT_THIS_FIELD = frozenset({
    'required', 'null', 'blank', 'empty', 'max_length', 'min_length', 'max_value', 'min_value',
    'max_string_length', 'invalid_choice', 'not_a_list', 'incorrect_type', 'does_not_exist', 'unique',
})


def _is_about_this_field(detail):
    """Whether the first message in [detail] makes no sense without its field."""
    while isinstance(detail, (list, dict)) and detail:
        detail = detail[0] if isinstance(detail, list) else next(iter(detail.values()))
    return getattr(detail, 'code', None) in _ABOUT_THIS_FIELD


def _first_message(detail, always_name_field):
    """Flatten DRF error detail into one human-readable sentence."""
    if isinstance(detail, list):
        return _first_message(detail[0], always_name_field) if detail else ''
    if isinstance(detail, dict):
        for key, value in detail.items():
            msg = _first_message(value, always_name_field)
            if key in ('non_field_errors', 'detail') or isinstance(key, int):
                return msg
            if not (always_name_field or _is_about_this_field(value)):
                return msg
            label = tr(key.replace('_', ' ').capitalize())
            return f'{label}: {msg}' if msg else label
        return ''
    return tr(str(detail))


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    request = context.get('request')
    path = request.path if request is not None else ''
    detail = exc.detail if isinstance(exc, exceptions.APIException) else response.data
    # The admin panel has long forms: there the field is always named.
    message = _first_message(detail, path.startswith('/api/admin/')) or tr('Request failed.')

    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        response.status_code = status.HTTP_401_UNAUTHORIZED
        if isinstance(exc, exceptions.NotAuthenticated) and path.startswith('/api/admin/'):
            message = 'Unauthorized'

    if path.startswith('/api/admin/'):
        return Response({'error': message}, status=response.status_code, headers=response.headers)

    body = {'success': False, 'message': message}
    if isinstance(detail, dict):
        body['errors'] = detail
    return Response(body, status=response.status_code, headers=response.headers)
