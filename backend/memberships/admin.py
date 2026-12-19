from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect

from .models import AthletePass, Subscription, MembershipBenefit, MembershipPlan, MembershipPlanVersion, MembershipPrice
from .service import can_manage_catalogue, publish_version, retire_version


class MembershipAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return can_manage_catalogue(request.user)

    def has_view_permission(self, request, obj=None):
        return can_manage_catalogue(request.user)

    def has_add_permission(self, request):
        return can_manage_catalogue(request.user)

    def has_change_permission(self, request, obj=None):
        return can_manage_catalogue(request.user)

    def has_delete_permission(self, request, obj=None):
        return False

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError as error:
            # Django has rolled back its entire change form, including the inlines.
            self.message_user(request, " ".join(error.messages), level=messages.ERROR)
            return HttpResponseRedirect(request.path)


@admin.register(MembershipPlan)
class PlanAdmin(MembershipAdmin):
    list_display = ("slug", "is_synthetic", "created_at")
    readonly_fields = ("is_synthetic", "created_at")
    search_fields = ("slug",)

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "slug") if obj else self.readonly_fields


class DraftTermInline(admin.TabularInline):
    extra = 0

    def has_add_permission(self, request, obj=None):
        return can_manage_catalogue(request.user) and (obj is None or obj.state == MembershipPlanVersion.State.DRAFT)

    def has_change_permission(self, request, obj=None):
        return self.has_add_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self.has_add_permission(request, obj)

    def has_view_permission(self, request, obj=None):
        return can_manage_catalogue(request.user)


class MembershipPriceInline(DraftTermInline):
    model = MembershipPrice


class MembershipBenefitInline(DraftTermInline):
    model = MembershipBenefit


@admin.register(MembershipPlanVersion)
class PlanVersionAdmin(MembershipAdmin):
    list_display = ("plan", "number", "name", "state", "venue", "accepts_new_purchases")
    list_filter = ("state", "venue", "plan__is_synthetic")
    list_select_related = ("plan", "venue")
    search_fields = ("plan__slug", "name")
    readonly_fields = ("state", "published_at", "retired_at", "created_at")
    inlines = (MembershipPriceInline, MembershipBenefitInline)
    actions = ("publish_selected", "retire_selected")

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (obj is None or obj.state == MembershipPlanVersion.State.DRAFT)

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "plan", "number") if obj else self.readonly_fields

    def apply_transition(self, request, queryset, operation, success_message):
        version_ids = list(queryset.values_list("pk", flat=True)[:2])
        if len(version_ids) != 1:
            self.message_user(request, "Select exactly one membership version.", level=messages.ERROR)
            return
        try:
            operation(version_ids[0], request.user)
        except ValidationError as error:
            self.message_user(request, " ".join(error.messages), level=messages.ERROR)
        else:
            self.message_user(request, success_message, level=messages.SUCCESS)

    @admin.action(description="Publish the selected draft version", permissions=["change"])
    def publish_selected(self, request, queryset):
        self.apply_transition(request, queryset, publish_version, "Membership version published.")

    @admin.action(description="Retire the selected published version", permissions=["change"])
    def retire_selected(self, request, queryset):
        self.apply_transition(request, queryset, retire_version, "Membership version retired.")
@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = (
        "reference",
        "customer",
        "plan",
        "plan_version",
        "interval",
        "status",
        "starts_at",
        "ends_at",
        "provenance",
    )
    list_filter = ("status", "interval", "provenance", "venue")
    search_fields = ("reference", "customer__email", "plan__slug", "order_reference")
    readonly_fields = [field.name for field in Subscription._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(AthletePass)
class AthletePassAdmin(admin.ModelAdmin):
    list_display = (
        "reference",
        "customer",
        "subscription",
        "venue",
        "token_preview",
        "status",
        "issued_at",
        "verification_count",
        "last_verified_at",
    )
    list_filter = ("status", "venue")
    search_fields = ("reference", "customer__email", "subscription__reference", "token_preview")
    readonly_fields = [field.name for field in AthletePass._meta.fields if field.name != "token_digest"]
    exclude = ("token_digest",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
