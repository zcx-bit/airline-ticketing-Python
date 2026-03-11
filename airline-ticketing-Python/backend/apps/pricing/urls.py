from django.urls import path

from apps.pricing import views

urlpatterns = [
    path("api/v1/pricing/models/", views.list_pricing_models),
    path("api/v1/pricing/models/active/", views.active_pricing_model),
    path("api/v1/pricing/models/train/", views.train_pricing_model),
    path("api/v1/pricing/models/<str:version>/activate/", views.activate_pricing_model),
    path("api/v1/pricing/preview/", views.preview_pricing_model),
]
