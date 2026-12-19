from django.contrib import admin

from config.admin_tools import PlatformReadOnlyAdmin

from .models import Reservation


@admin.register(Reservation)
class ReservationAdmin(PlatformReadOnlyAdmin):
    list_display = ("reference", "facility", "customer", "starts_at", "status", "cancelled_at")
    list_filter = ("status", "facility__venue")
    list_select_related = ("facility", "customer")
    search_fields = ("reference", "facility__name", "customer__email")
    ordering = ("-starts_at",)
