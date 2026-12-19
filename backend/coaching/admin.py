from django.contrib import admin

from config.admin_tools import PlatformReadOnlyAdmin

from .models import CoachProfile, TrainingAttendance, TrainingBatch, TrainingProgramme, TrainingSession


@admin.register(TrainingSession)
class TrainingSessionAdmin(PlatformReadOnlyAdmin):
    list_display = ("pk", "facility", "starts_at", "ends_at", "status")
    list_filter = ("status", "facility__venue")
    list_select_related = ("facility",)
    search_fields = ("facility__name",)
    ordering = ("-starts_at",)


admin.site.register([CoachProfile, TrainingProgramme, TrainingBatch, TrainingAttendance], PlatformReadOnlyAdmin)
