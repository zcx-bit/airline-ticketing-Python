from __future__ import annotations

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.supply.models import Aircraft, Airport, Flight, FlightInstance, Route, SeatLayout
from apps.shopping.services import FLIGHT_SEARCH_CACHE_NAMESPACE
from core.cache_version import bump_cache_version


@receiver(post_save, sender=Airport, dispatch_uid="airport_bump_flight_search_cache")
@receiver(post_delete, sender=Airport, dispatch_uid="airport_delete_bump_flight_search_cache")
@receiver(post_save, sender=Route, dispatch_uid="route_bump_flight_search_cache")
@receiver(post_delete, sender=Route, dispatch_uid="route_delete_bump_flight_search_cache")
@receiver(post_save, sender=Aircraft, dispatch_uid="aircraft_bump_flight_search_cache")
@receiver(post_delete, sender=Aircraft, dispatch_uid="aircraft_delete_bump_flight_search_cache")
@receiver(post_save, sender=SeatLayout, dispatch_uid="seatlayout_bump_flight_search_cache")
@receiver(post_delete, sender=SeatLayout, dispatch_uid="seatlayout_delete_bump_flight_search_cache")
@receiver(post_save, sender=Flight, dispatch_uid="flight_bump_flight_search_cache")
@receiver(post_delete, sender=Flight, dispatch_uid="flight_delete_bump_flight_search_cache")
@receiver(post_save, sender=FlightInstance, dispatch_uid="instance_bump_flight_search_cache")
@receiver(post_delete, sender=FlightInstance, dispatch_uid="instance_delete_bump_flight_search_cache")
def invalidate_search_cache_on_supply_change(**kwargs):
    bump_cache_version(FLIGHT_SEARCH_CACHE_NAMESPACE)
