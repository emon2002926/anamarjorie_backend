from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'Diario de Mama — content'
admin.site.site_title = 'Diario de Mama'
admin.site.index_title = 'Regions, daily photos, quotes and pages'

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('api/v1/', include('core.api_v1')),
    path('api/admin/', include('adminpanel.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
