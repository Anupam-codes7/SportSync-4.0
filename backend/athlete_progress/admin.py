from django.contrib import admin

from config.admin_tools import PlatformReadOnlyAdmin

from .models import Achievement, Award


@admin.register(Achievement)
class AchievementAdmin(PlatformReadOnlyAdmin):
    list_display = ("name", "category", "version", "active")
    list_filter = ("category", "active")
    search_fields = ("slug", "name")


@admin.register(Award)
class AwardAdmin(PlatformReadOnlyAdmin):
    list_display = ("customer", "achievement", "earned_at", "eligible")
    list_filter = ("eligible",)
    search_fields = ("customer__email", "achievement__name")
    list_select_related = ("customer", "achievement")
