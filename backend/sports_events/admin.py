from django.contrib import admin

from config.admin_tools import PlatformReadOnlyAdmin

from .models import Event, Registration


@admin.register(Event)
class EventAdmin(PlatformReadOnlyAdmin):
    list_display = ("title", "facility", "starts_at", "status")
    list_filter = ("status", "facility__venue")
    list_select_related = ("facility",)
    search_fields = ("title", "facility__name")
    ordering = ("-starts_at",)


admin.site.register(Registration, PlatformReadOnlyAdmin)
