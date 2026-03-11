from django.urls import path

from apps.inventory import views

urlpatterns = [
    path("api/v1/holds", views.create_hold, name="hold-create-no-slash"),
    path("api/v1/holds/", views.create_hold, name="hold-create"),
    path("api/v1/holds/<str:hold_id>", views.get_hold, name="hold-detail-no-slash"),
    path("api/v1/holds/<str:hold_id>/", views.get_hold, name="hold-detail"),
    path("api/v1/holds/<str:hold_id>/release", views.release_hold, name="hold-release-no-slash"),
    path("api/v1/holds/<str:hold_id>/release/", views.release_hold, name="hold-release"),
]
