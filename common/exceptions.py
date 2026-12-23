"""One exception handler for both APIs.

- Mobile API (/api/v1/): {"success": false, "message": "...", "errors": {...}}
  — the shape the Flutter ApiServices reads.
- Admin API (/api/admin/): {"error": "..."} — the shape the admin panel reads.
"""

from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from .i18n import tr


def _first_message(detail):
    """Flatten DRF error detail into one human-readable sentence."""
    if isinstance(detail, list):
        return _first_message(detail[0]) if detail else ''
    if isinstance(detail, dict):
        for key, value in detail.items():
            msg = _first_message(value)
            if key in ('non_field_errors', 'detail') or isinstance(key, int):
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
    message = _first_message(detail) or tr('Request failed.')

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
