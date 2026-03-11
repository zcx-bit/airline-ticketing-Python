from django.urls import path

from apps.member import views

urlpatterns = [
    # compatibility with the provided demo UI
    path("member/send-code", views.send_code, name="member-send-code"),
    path("member/login", views.login, name="member-login"),

    path("passenger/query-mine", views.query_mine, name="passenger-query-mine"),
    path("passenger/save", views.save_passenger, name="passenger-save"),
    path("passenger/delete/<int:id>", views.delete_passenger, name="passenger-delete"),
    path("profile/summary", views.profile_summary, name="member-profile-summary"),
]

