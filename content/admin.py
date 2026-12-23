from django.contrib import admin
from django.utils.html import format_html

from .models import DailyQuote, Faq, InspirationPhoto, Page, Region, RegionPhoto


def thumb(image):
    if not image:
        return '—'
    return format_html('<img src="{}" style="height:48px;border-radius:6px" />', image.url)


class RegionPhotoInline(admin.TabularInline):
    model = RegionPhoto
    extra = 1
    fields = ['language', 'position', 'image', 'preview']
    readonly_fields = ['preview']

    @admin.display(description='Preview')
    def preview(self, obj):
        return thumb(obj.image)


class InspirationPhotoInline(RegionPhotoInline):
    model = InspirationPhoto


@admin.register(Region)
class RegionAdmin(admin.ModelAdmin):
    list_display = ['name', 'order', 'is_active', 'photo_count', 'cover']
    list_editable = ['order', 'is_active']
    prepopulated_fields = {'slug': ('name',)}
    inlines = [RegionPhotoInline, InspirationPhotoInline]

    @admin.display(description='Daily photos')
    def photo_count(self, obj):
        return obj.photos.count()

    @admin.display(description='Cover')
    def cover(self, obj):
        return thumb(obj.cover_image)


@admin.register(DailyQuote)
class DailyQuoteAdmin(admin.ModelAdmin):
    list_display = ['language', 'position', 'text', 'banner']
    list_filter = ['language']
    ordering = ['position']

    @admin.display(description='Banner')
    def banner(self, obj):
        return thumb(obj.image)


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ['title', 'slug', 'updated_at']


@admin.register(Faq)
class FaqAdmin(admin.ModelAdmin):
    list_display = ['question', 'order', 'is_active']
    list_editable = ['order', 'is_active']
