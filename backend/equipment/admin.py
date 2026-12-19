from django.contrib import admin

from .models import (
    EquipmentAsset, EquipmentAuditEvent, EquipmentItem, EquipmentMaintenance,
    EquipmentRental, EquipmentRentalAsset, VenueEquipmentStock,
)

class EquipmentReadOnlyAdmin(admin.ModelAdmin):
    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register([EquipmentItem, VenueEquipmentStock, EquipmentAsset, EquipmentRental,
                     EquipmentRentalAsset, EquipmentMaintenance, EquipmentAuditEvent], EquipmentReadOnlyAdmin)
