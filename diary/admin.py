from django.contrib import admin

from .models import DayFavorite, DiaryEntry, EntryMedia, UserBackground


class EntryMediaInline(admin.TabularInline):
    model = EntryMedia
    extra = 0


@admin.register(DiaryEntry)
class DiaryEntryAdmin(admin.ModelAdmin):
    list_display = ['user', 'child', 'date', 'region', 'updated_at']
    list_filter = ['region']
    search_fields = ['user__email']
    date_hierarchy = 'date'
    inlines = [EntryMediaInline]


@admin.register(DayFavorite)
class DayFavoriteAdmin(admin.ModelAdmin):
    list_display = ['user', 'child', 'date']
    search_fields = ['user__email']


@admin.register(UserBackground)
class UserBackgroundAdmin(admin.ModelAdmin):
    list_display = ['user', 'position']
    search_fields = ['user__email']
