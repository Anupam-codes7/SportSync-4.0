from django.contrib import admin, messages
from django.db import OperationalError
from django.http import HttpResponseRedirect

from config.admin_tools import PlatformReadOnlyAdmin
from reservations.service import (
    TRANSIENT_LOCK_ERRORS, InventoryConflict, ensure_inventory_preserves_reservations, inventory_lock_budget,
)

from .models import ClubAction, ClubApplication, Facility, FacilityBlock, OperatingPeriod, ScheduleException, Sport, Venue


@admin.register(ClubApplication)
class ClubApplicationAdmin(PlatformReadOnlyAdmin):
    list_display = ("reference", "applicant", "status", "venue", "updated_at")
    list_select_related = ("applicant", "venue")
    list_filter = ("status",)
    search_fields = ("=reference", "applicant__email", "venue__name")
    ordering = ("-updated_at",)


@admin.register(ClubAction)
class ClubActionAdmin(PlatformReadOnlyAdmin):
    list_display = ("application", "action", "actor", "resulting_status", "recorded_at")
    list_select_related = ("application", "actor")
    list_filter = ("action", "resulting_status")
    search_fields = ("actor__email", "note")
    ordering = ("-recorded_at",)


@admin.register(Sport)
class SportAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "setting", "is_published", "featured_order", "updated_at")
    list_filter = ("is_published", "setting", "category")
    search_fields = ("name", "slug", "category")
    prepopulated_fields = {"slug": ("name",)}


class PlatformInventoryAdmin(admin.ModelAdmin):
    # Venue grants do not confer Django admin inventory access.
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        if request.method != "POST":
            return super().changeform_view(request, object_id, form_url, extra_context)
        # Django wraps mutating change forms in a transaction. Catch outside it so
        # rejected schedules and their inlines roll back together.
        try:
            with inventory_lock_budget():
                return super().changeform_view(request, object_id, form_url, extra_context)
        except InventoryConflict as error:
            message = str(error)
        except OperationalError as error:
            if not error.args or error.args[0] not in TRANSIENT_LOCK_ERRORS:
                raise
            message = "Inventory is busy. Review the current configuration and try the change again."
        self.message_user(request, message, level=messages.ERROR)
        return HttpResponseRedirect(request.path)


@admin.register(Venue)
class VenueAdmin(PlatformInventoryAdmin):
    list_display = ("name", "slug", "time_zone", "is_published", "is_synthetic")
    list_filter = ("is_published", "is_synthetic")
    readonly_fields = ("is_synthetic", "marketplace_owner")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("sports",)

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.marketplace_owner_id:
            return (*self.readonly_fields, "slug", "is_published")
        return self.readonly_fields

    def save_model(self, request, obj, form, change):
        if change:
            Venue.objects.select_for_update().get(pk=obj.pk)
            list(Facility.objects.select_for_update().filter(venue=obj).order_by("pk").values_list("pk", flat=True))
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        for facility in form.instance.facilities.select_related("venue").all():
            ensure_inventory_preserves_reservations(facility)


class OperatingPeriodInline(admin.TabularInline):
    model = OperatingPeriod
    extra = 0


class ScheduleExceptionInline(admin.TabularInline):
    model = ScheduleException
    extra = 0


class FacilityBlockInline(admin.TabularInline):
    model = FacilityBlock
    extra = 0


@admin.register(Facility)
class FacilityAdmin(PlatformInventoryAdmin):
    list_display = ("name", "venue", "facility_type", "participant_capacity", "slot_minutes", "is_published", "is_active")
    list_filter = ("venue", "facility_type", "is_published", "is_active")
    search_fields = ("name", "slug", "venue__name")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("sports",)
    inlines = (OperatingPeriodInline, ScheduleExceptionInline, FacilityBlockInline)

    def get_readonly_fields(self, request, obj=None):
        return ("venue",) if obj else ()

    def save_model(self, request, obj, form, change):
        Venue.objects.select_for_update().get(pk=obj.venue_id)
        if change:
            Facility.objects.select_for_update().get(pk=obj.pk)
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        ensure_inventory_preserves_reservations(form.instance)
