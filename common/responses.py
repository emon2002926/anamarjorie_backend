"""Response helpers for the mobile API envelope: {success, message, data}."""

from rest_framework import status as http_status
from rest_framework.response import Response

from .i18n import tr


def ok(data=None, message='', status=http_status.HTTP_200_OK):
    return Response({'success': True, 'message': tr(message), 'data': data}, status=status)


def created(data=None, message='Created'):
    return ok(data, message, status=http_status.HTTP_201_CREATED)
