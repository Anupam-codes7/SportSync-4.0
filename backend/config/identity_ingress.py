from ipaddress import ip_address
from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers

from accounts.security import api_error


class IdentityIngressMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
                if request.path_info == "/api/health/":
            print(
                "INGRESS_DIAGNOSTIC",
                "peer=", request.META.get("REMOTE_ADDR"),
                "proto=", repr(request.META.get("HTTP_X_FORWARDED_PROTO")),
                "scheme=", request.META.get("wsgi.url_scheme"),
                flush=True,
            )
        if not settings.DEBUG and request.META.get("HTTP_X_FORWARDED_PROTO") == "https":
            try:
                peer = ip_address(request.META.get("REMOTE_ADDR", ""))
            except ValueError:
                peer = None
            if peer and any(peer in network for network in settings.TRUSTED_HTTPS_PROXY_NETWORKS):
                request.META["wsgi.url_scheme"] = "https"
        if not settings.IDENTITY_PRODUCTION_ENABLED:
            return self.get_response(request)

        path = request.path_info
        host = request.get_host()
        admin_host = settings.PRODUCTION_ADMIN_HOST
        admin_path = path == "/admin" or path.startswith("/admin/")
        api_path = path.startswith("/api/")
        if admin_path and host != admin_host:
            return HttpResponse(status=404)
        if api_path and host != settings.PRODUCTION_API_HOST:
            if host != admin_host or path != "/api/v1/auth/mfa/":
                return HttpResponse(status=404)

        if (admin_path or api_path) and request.method not in {"GET", "HEAD", "OPTIONS", "TRACE"}:
            origin = request.headers.get("Origin")
            expected = f"https://{admin_host}" if host == admin_host else settings.IDENTITY_APP_ORIGIN
            if origin is None and host == admin_host:
                try:
                    referer = urlsplit(request.headers.get("Referer", ""))
                    origin = f"{referer.scheme}://{referer.netloc}"
                except ValueError:
                    pass
            if origin != expected:
                return api_error("csrf_failed", "Request origin could not be verified.", 403)
            if not request.is_secure():
                return api_error("csrf_failed", "HTTPS is required.", 403)

        response = self.get_response(request)
        if api_path or admin_path:
            add_never_cache_headers(response)
        return response
