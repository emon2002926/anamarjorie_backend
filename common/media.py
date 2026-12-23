"""Serves uploaded files (Coolify/Docker has no separate web server in front)."""

import re

from django.conf import settings
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.views.static import serve

CHUNK = 64 * 1024


def serve_media(request, path):
    if '\x00' in path:
        raise Http404
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    # The slim production container has no system MIME mapping for WebP.
    if path.startswith('optimized/') and path.endswith('.webp'):
        response['Content-Type'] = 'image/webp'
    # Versioned image URLs can be reused by this device, never shared proxies.
    if path.startswith('optimized/') or 'v' in request.GET:
        response['Cache-Control'] = 'private, max-age=604800, immutable'
    else:
        response['Cache-Control'] = 'private, no-cache'
    if response.status_code != 200:
        return response
    response['Accept-Ranges'] = 'bytes'
    return _part(request, response) or response


def _part(request, full):
    """The bytes asked for in the Range header, or None to send the whole file.

    iPhones only play video and audio from servers that can send a file in parts."""
    match = re.fullmatch(r'bytes=(\d*)-(\d*)', request.headers.get('Range', '').strip())
    if not match or match.groups() == ('', ''):
        return None
    if request.headers.get('If-Range') not in (None, full.get('Last-Modified')):
        return None  # the file changed since the first part
    size = int(full['Content-Length'])
    first, last = match.groups()
    if first:
        start, end = int(first), min(int(last), size - 1) if last else size - 1
    else:  # "-500": the last 500 bytes
        start, end = max(size - int(last), 0), size - 1
    if start > end or start >= size:
        full.close()
        return HttpResponse(status=416, headers={'Content-Range': f'bytes */{size}'})

    file = full.file_to_stream

    def chunks():
        file.seek(start)
        left = end - start + 1
        while left > 0 and (data := file.read(min(CHUNK, left))):
            left -= len(data)
            yield data

    part = StreamingHttpResponse(chunks(), status=206)
    for name, value in full.items():
        part[name] = value
    part['Content-Length'] = end - start + 1
    part['Content-Range'] = f'bytes {start}-{end}/{size}'
    part._resource_closers.append(full.close)
    return part
