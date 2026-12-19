from django.urls import path

from . import payment_views, refund_views, views

urlpatterns = [
    path("", views.customer_orders),
    path("<str:reference>/", views.customer_order_detail),
    path("<str:reference>/cancel/", views.customer_order_cancel),
    path("<str:reference>/payments/", payment_views.customer_payments),
    path("<str:reference>/receipt/", payment_views.customer_receipt),
    path("<str:reference>/refunds/", refund_views.customer_order_refunds),
    path("refunds/<str:reference>/withdraw/", refund_views.customer_refund_withdraw),
    path("adjustments/<str:reference>/", refund_views.customer_adjustment),
]
