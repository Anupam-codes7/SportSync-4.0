from django.urls import path

from . import payment_views, refund_views, views

urlpatterns = [
    path("leads/", views.sales_leads),
    path("leads/<str:reference>/", views.sales_lead_detail),
    path("customers/lookup/", views.sales_customer_lookup),
    path("orders/", views.sales_orders),
    path("orders/<str:reference>/", views.sales_order_detail),
    path("orders/<str:reference>/cancel/", views.sales_order_cancel),
    path("orders/<str:reference>/payments/", payment_views.staff_record_payment),
    path("orders/<str:reference>/receipt/", payment_views.staff_receipt),
    path("payments/", payment_views.staff_payments),
    path("payments/<str:reference>/verify/", payment_views.staff_verify_payment),
    path("payments/<str:reference>/reject/", payment_views.staff_reject_payment),
    path("orders/<str:reference>/refunds/", refund_views.staff_order_refunds),
    path("orders/<str:reference>/audit/", refund_views.order_financial_audit),
    path("refunds/", refund_views.staff_refunds),
    path("refunds/<str:reference>/", refund_views.staff_refund_detail),
    path("refunds/<str:reference>/<str:action>/", refund_views.staff_refund_action),
    path("reconciliations/", refund_views.staff_reconciliations),
    path("reconciliations/<str:reference>/", refund_views.staff_reconciliation_detail),
    path("adjustments/<str:reference>/", refund_views.staff_adjustment),
]
