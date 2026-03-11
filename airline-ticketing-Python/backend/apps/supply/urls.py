from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.supply import views

router = DefaultRouter()
router.register(r"airports", views.AirportViewSet, basename="airport")
router.register(r"routes", views.RouteViewSet, basename="route")
router.register(r"aircraft", views.AircraftViewSet, basename="aircraft")
router.register(r"seat-layouts", views.SeatLayoutViewSet, basename="seat-layout")
router.register(r"flights", views.FlightViewSet, basename="flight")
router.register(r"flight-instances", views.FlightInstanceViewSet, basename="flight-instance")

urlpatterns = [
    path("api/v1/", include(router.urls)),
]

