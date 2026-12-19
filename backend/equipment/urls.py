from django.urls import path
from . import views

urlpatterns = [
    path("", views.catalogue), path("<uuid:reference>/", views.catalogue),
    path("me/rentals/", views.customer_rentals), path("me/rentals/<uuid:reference>/cancel/", views.customer_cancel),
    path("me/commitments/", views.commitments), path("staff/", views.workspace),
    path("staff/items/", views.manage_item), path("staff/items/<uuid:reference>/", views.manage_item),
    path("staff/items/<uuid:reference>/stocks/", views.add_venue_stock),
    path("staff/stocks/<uuid:reference>/", views.stock_detail),
    path("staff/stocks/<uuid:reference>/maintenance/<uuid:case_reference>/clear/", views.clear_hold),
    *[path(f"staff/stocks/<uuid:reference>/{action}/", views.inventory_action, {"action": action})
      for action in ("adjust", "register", "retire", "maintenance")],
    *[path(f"staff/rentals/<uuid:reference>/{action}/", views.rental_action, {"action": action})
      for action in ("issue", "return", "cancel")],
]
