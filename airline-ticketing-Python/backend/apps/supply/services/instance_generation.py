from __future__ import annotations

from datetime import date, timedelta

from apps.supply.models import Flight, FlightInstance


def flight_runs_on_date(days_of_week: str, departure_date: date) -> bool:
    normalized = (days_of_week or "").strip()
    if len(normalized) != 7 or any(ch not in {"0", "1"} for ch in normalized):
        normalized = "1111111"
    return normalized[departure_date.weekday()] == "1"


def generate_flight_instances(*, start_date: date, days: int = 15) -> int:
    created_count = 0
    flights = Flight.objects.select_related("route", "aircraft").filter(active=True)
    for offset in range(days):
        target_date = start_date + timedelta(days=offset)
        for flight in flights:
            if not flight_runs_on_date(flight.days_of_week, target_date):
                continue
            _, created = FlightInstance.objects.get_or_create(
                flight=flight,
                departure_date=target_date,
            )
            if created:
                created_count += 1
    return created_count
