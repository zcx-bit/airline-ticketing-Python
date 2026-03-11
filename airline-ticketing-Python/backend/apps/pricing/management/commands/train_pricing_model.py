from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.pricing.services import PricingModelTrainingService


class Command(BaseCommand):
    help = "Train a Milestone 7 pricing model and optionally activate it"

    def add_arguments(self, parser):
        parser.add_argument("--days-ahead", type=int, default=45)
        parser.add_argument("--samples-per-instance", type=int, default=24)
        parser.add_argument("--activate", action="store_true")
        parser.add_argument("--include-order-history", action="store_true")
        parser.add_argument("--ensure-future-instances", action="store_true")
        parser.add_argument("--random-seed", type=int, default=42)
        parser.add_argument("--notes", default="")

    def handle(self, *args, **options):
        result = PricingModelTrainingService.train(
            days_ahead=options["days_ahead"],
            samples_per_instance=options["samples_per_instance"],
            activate=options["activate"],
            include_order_history=options["include_order_history"],
            ensure_future_instances=options["ensure_future_instances"],
            random_seed=options["random_seed"],
            notes=options["notes"],
        )
        artifact = result["artifact"]
        self.stdout.write(
            self.style.SUCCESS(
                f"Trained pricing model {artifact.version} "
                f"(active={artifact.is_active}, rows={result['training_summary']['rows']}, "
                f"mae={result['metrics']['mae']}, rmse={result['metrics']['rmse']})"
            )
        )
        self.stdout.write(f"artifact_path={result['artifact_path']}")
        self.stdout.write(f"dataset_path={result['dataset_path']}")
