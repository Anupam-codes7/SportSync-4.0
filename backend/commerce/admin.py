from django.contrib import admin

from config.admin_tools import PlatformReadOnlyAdmin

from .models import MembershipLead, MembershipOrder, MembershipPayment, OrderRequest, RefundCase, TaxProfile


@admin.register(TaxProfile)
class TaxProfileAdmin(PlatformReadOnlyAdmin):
    list_display = (
        "reference",
        "name",
        "venue",
        "tax_treatment",
        "total_tax_bps",
        "state",
        "is_synthetic",
        "is_verified_for_production",
    )
    list_filter = ("state", "tax_treatment", "is_synthetic", "is_verified_for_production")
    search_fields = ("reference", "name", "tax_code", "issuer_registration")


@admin.register(MembershipLead)
class MembershipLeadAdmin(PlatformReadOnlyAdmin):
    list_display = ("reference", "venue", "status", "assigned_to", "interested_plan", "created_at")
    list_filter = ("status", "venue")
    search_fields = ("reference", "prospect_name", "prospect_email", "customer__email")


@admin.register(MembershipOrder)
class MembershipOrderAdmin(PlatformReadOnlyAdmin):
    list_display = (
        "reference",
        "customer",
        "plan_version",
        "originating_venue",
        "interval",
        "total_amount_minor",
        "status",
        "provenance",
        "expires_at",
    )
    list_filter = ("status", "provenance", "interval")
    search_fields = ("reference", "customer__email", "plan__slug")


@admin.register(OrderRequest)
class OrderRequestAdmin(PlatformReadOnlyAdmin):
    list_display = ("customer", "actor", "operation", "order", "created_at")
    fields = list_display
    list_filter = ("operation",)


@admin.register(MembershipPayment)
class MembershipPaymentAdmin(PlatformReadOnlyAdmin):
    list_display = ("reference", "order", "method", "amount_minor", "currency", "status", "created_at")
    fields = (*list_display, "recorded_by", "reviewed_by", "reviewed_at", "external_mask", "evidence_mask")
    list_select_related = ("order",)
    list_filter = ("method", "status")
    search_fields = ("reference", "order__reference")
    ordering = ("-created_at",)


@admin.register(RefundCase)
class RefundCaseAdmin(PlatformReadOnlyAdmin):
    list_display = ("reference", "payment", "reason", "status", "approved_amount_minor", "requested_at")
    fields = (*list_display, "requested_by", "decided_by", "decided_at", "finalized_at", "support_mask")
    list_select_related = ("payment",)
    list_filter = ("status", "reason")
    search_fields = ("reference", "payment__reference")
    ordering = ("-requested_at",)
