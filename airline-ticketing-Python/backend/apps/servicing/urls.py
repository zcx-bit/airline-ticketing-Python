from django.urls import include, path

from apps.servicing import views

urlpatterns = [
    path("api/v1/", include(views.router.urls)),
    path("api/v1/orders/<str:order_no>/refund-quote/", views.refund_quote, name="refund-quote"),
    path("api/v1/orders/<str:order_no>/refund-submit/", views.refund_submit, name="refund-submit"),
    path("api/v1/orders/<str:order_no>/change-quote/", views.change_quote, name="change-quote"),
    path("api/v1/orders/<str:order_no>/change-submit/", views.change_submit, name="change-submit"),
    path("api/v1/orders/<str:order_no>/services/", views.service_list, name="order-service-list"),
]
