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

# Serve uploaded media (Coolify/Docker has no separate web server in front).
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
]
