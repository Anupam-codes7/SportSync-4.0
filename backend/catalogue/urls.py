from django.urls import path

from .facility_views import BookingAvailability, FacilityAvailability, FacilityDetail, FacilityList, VenueDetail, VenueList
from .views import CatalogueView, SportDetailView

urlpatterns = [
    path("sports/", CatalogueView.as_view(), name="sports-list"),
    path("sports/<slug:slug>/", SportDetailView.as_view(), name="sports-detail"),
    path("venues/", VenueList.as_view(), name="venues-list"),
    path("venues/<slug:venue_slug>/", VenueDetail.as_view(), name="venue-detail"),
    path("facilities/", FacilityList.as_view(), name="facilities-list"),
    path("venues/<slug:venue_slug>/facilities/", FacilityList.as_view(), name="venue-facilities"),
    path("venues/<slug:venue_slug>/facilities/<slug:facility_slug>/", FacilityDetail.as_view(), name="facility-detail"),
    path("venues/<slug:venue_slug>/facilities/<slug:facility_slug>/availability/", FacilityAvailability.as_view(),
         name="facility-availability"),
    path("venues/<slug:venue_slug>/facilities/<slug:facility_slug>/booking-availability/", BookingAvailability.as_view(),
         name="booking-availability"),
]
