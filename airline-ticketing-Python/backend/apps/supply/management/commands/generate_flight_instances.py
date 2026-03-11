from __future__ import annotations

from datetime import date

from django.core.management.base import BaseCommand

from apps.supply.services.instance_generation import generate_flight_instances


class Command(BaseCommand):
    help = "Generate future flight instances from active flight templates."

    def add_arguments(self, parser):
        parser.add_argument("--start-date", type=str, default=None, help="Start date in YYYY-MM-DD format. Defaults to today.")
        parser.add_argument("--days", type=int, default=15, help="How many future days to generate.")

    def handle(self, *args, **options):
        start_date = date.fromisoformat(options["start_date"]) if options["start_date"] else date.today()
        created_count = generate_flight_instances(start_date=start_date, days=options["days"])
        self.stdout.write(self.style.SUCCESS(f"Created {created_count} flight instances."))
