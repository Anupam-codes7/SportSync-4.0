from django.urls import path

from .views import MembershipPlanDetail, MembershipPlanList


urlpatterns = [
    path("membership-plans/", MembershipPlanList.as_view(), name="membership-plan-list"),
    path("membership-plans/<slug:slug>/", MembershipPlanDetail.as_view(), name="membership-plan-detail"),
]
