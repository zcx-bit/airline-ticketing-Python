from django.urls import path

from apps.offers import views

urlpatterns = [
    path("api/v1/offers/quote", views.quote_offer, name="offer-quote-no-slash"),
    path("api/v1/offers/quote/", views.quote_offer, name="offer-quote"),
    path("api/v1/offers/<str:offer_id>", views.get_offer, name="offer-detail-no-slash"),
    path("api/v1/offers/<str:offer_id>/", views.get_offer, name="offer-detail"),
]
