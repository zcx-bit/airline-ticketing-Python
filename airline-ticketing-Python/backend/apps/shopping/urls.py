from django.urls import path

from apps.shopping import views

urlpatterns = [
    path("api/v1/home/landing/", views.landing, name="home-landing"),
    path("api/v1/search/flights/", views.search_flights, name="flight-search"),
    path("api/v1/search/flights", views.search_flights, name="flight-search-no-slash"),
]
