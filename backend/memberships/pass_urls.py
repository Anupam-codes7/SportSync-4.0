from django.urls import path

from . import pass_views


urlpatterns = [
    path("current/", pass_views.current_pass, name="athlete-pass-current"),
    path("verify/", pass_views.verify_pass, name="athlete-pass-verify"),
    path("<str:reference>/rotate/", pass_views.rotate_pass, name="athlete-pass-rotate"),
]
