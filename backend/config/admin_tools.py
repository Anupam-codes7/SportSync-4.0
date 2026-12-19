from django.contrib import admin

from memberships.service import can_manage_catalogue


class PlatformReadOnlyAdmin(admin.ModelAdmin):
    list_per_page = 30

    def has_module_permission(self, request):
        return can_manage_catalogue(request.user)

    def has_view_permission(self, request, obj=None):
        return can_manage_catalogue(request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
