from django.urls import path

from apps.journey import views

urlpatterns = [
    path("api/v1/orders/<str:order_no>/journey/", views.journey_overview, name="journey-overview"),
    path("api/v1/orders/<str:order_no>/seat-map/", views.seat_map, name="journey-seat-map"),
    path("api/v1/orders/<str:order_no>/seat-select/", views.seat_select, name="journey-seat-select"),
    path("api/v1/orders/<str:order_no>/seat-release/", views.seat_release, name="journey-seat-release"),
    path("api/v1/orders/<str:order_no>/baggage-quote/", views.baggage_quote, name="journey-baggage-quote"),
    path("api/v1/orders/<str:order_no>/baggage-purchase/", views.baggage_purchase, name="journey-baggage-purchase"),
    path("api/v1/orders/<str:order_no>/checkin-eligibility/", views.checkin_eligibility, name="journey-checkin-eligibility"),
    path("api/v1/orders/<str:order_no>/checkin-submit/", views.checkin_submit, name="journey-checkin-submit"),
    path("api/v1/orders/<str:order_no>/boarding-passes/", views.boarding_pass_list, name="journey-boarding-passes"),
]
