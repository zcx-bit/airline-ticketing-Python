from django.urls import path

from apps.orders import views

urlpatterns = [
    path("api/v1/orders/", views.orders_collection, name="orders-collection"),
    path("api/v1/orders/<str:order_no>/", views.order_detail, name="order-detail"),
    path("api/v1/orders/<str:order_no>/summary/", views.order_summary, name="order-summary"),
    path("api/v1/payments/intents/", views.create_payment_intent, name="payment-intent-create"),
    path("api/v1/payments/webhook/", views.payment_webhook, name="payment-webhook"),
]
