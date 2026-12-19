from django.contrib import admin

from config.admin_tools import PlatformReadOnlyAdmin

from .models import User, VenueRoleAssignment


@admin.register(User)
class AccountAdmin(PlatformReadOnlyAdmin):
    fields = ("email", "first_name", "last_name", "is_active", "is_staff", "is_superuser", "email_verified_at", "date_joined")
    list_display = ("email", "first_name", "last_name", "is_active", "is_superuser", "email_verified_at")
    list_filter = ("is_active", "is_staff", "is_superuser")
    search_fields = ("email", "first_name", "last_name")
    ordering = ("email",)


@admin.register(VenueRoleAssignment)
class VenueRoleAdmin(PlatformReadOnlyAdmin):
    fields = ("user", "venue", "role", "granted_by", "granted_at", "revoked_by", "revoked_at")
    list_display = ("user", "venue", "role", "granted_at", "revoked_at")
    list_filter = ("role", "venue")
    search_fields = ("user__email", "venue__name")
    list_select_related = ("user", "venue")
