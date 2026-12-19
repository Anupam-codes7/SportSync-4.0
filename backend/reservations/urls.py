from django.urls import path

from . import views


urlpatterns = [
    path("", views.reservations, name="reservations-list"),
    path("<str:reference>/", views.detail, name="reservation-detail"),
    path("<str:reference>/cancel/", views.cancel, name="reservation-cancel"),
]
