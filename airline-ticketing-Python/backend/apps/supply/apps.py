from django.apps import AppConfig


class SupplyConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.supply"
    verbose_name = "Supply"



    def ready(self):
        from apps.supply import signals  # noqa: F401
