from django.contrib import admin

from apps.ops.models import OpsUser


@admin.register(OpsUser)
class OpsUserAdmin(admin.ModelAdmin):
    list_display = ("id", "username", "display_name", "role", "is_active", "last_login_at")
    list_filter = ("role", "is_active")
    search_fields = ("username", "display_name")
    readonly_fields = ("created_at", "updated_at", "last_login_at")
