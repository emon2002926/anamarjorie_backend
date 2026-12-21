from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

admin.site.site_header = 'Diario de Mama — content'
admin.site.site_title = 'Diario de Mama'
admin.site.index_title = 'Regions, daily photos, quotes and pages'

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('api/v1/', include('core.api_v1')),
    path('api/admin/', include('adminpanel.urls')),
]

def serve_media(request, path):
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    # The slim production container has no system MIME mapping for WebP.
    if path.startswith('optimized/') and path.endswith('.webp'):
        response['Content-Type'] = 'image/webp'
    # Versioned image URLs can be reused by this device, never shared proxies.
    if path.startswith('optimized/') or 'v' in request.GET:
        response['Cache-Control'] = 'private, max-age=604800, immutable'
    else:
        response['Cache-Control'] = 'private, no-cache'
    return response


# Serve uploaded media (Coolify/Docker has no separate web server in front).
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve_media),
]
