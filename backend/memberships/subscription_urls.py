from django.urls import path

from . import subscription_views


urlpatterns = [
    path("", subscription_views.subscriptions, name="subscriptions-list"),
    path("current/", subscription_views.current_subscription, name="subscriptions-current"),
    path("<str:reference>/", subscription_views.detail, name="subscription-detail"),
]
