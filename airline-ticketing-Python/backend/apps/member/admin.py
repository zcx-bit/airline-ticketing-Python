from django.contrib import admin

from apps.member.models import Member, Passenger


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ("id", "mobile", "created_at")
    search_fields = ("mobile",)


@admin.register(Passenger)
class PassengerAdmin(admin.ModelAdmin):
    list_display = ("id", "member", "name", "id_card", "passenger_type")
    search_fields = ("name", "id_card", "member__mobile")
    list_filter = ("passenger_type",)

