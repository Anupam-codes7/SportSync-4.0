"""Resource limits and logging for the hosted WSGI process."""

import logging
import os
from copy import copy


class SanitizedFormatter(logging.Formatter):
    def format(self, record):
        safe = copy(record)
        safe.msg = ""
        safe.args = ()
        safe.exc_info = safe.exc_text = safe.stack_info = None
        return super().format(safe)

bind = f"0.0.0.0:{int(os.environ.get('PORT', '10000'))}"
workers = 1
worker_class = "gthread"
threads = 2
timeout = 45
graceful_timeout = 25
keepalive = 5

# Django owns the trusted proxy policy. Do not take WSGI path overrides from headers.
secure_scheme_headers = {}
forwarder_headers = ""

# Request targets can contain sensitive query strings. Retain process errors only.
accesslog = None
errorlog = "-"
loglevel = "warning"
capture_output = False
logconfig_dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"sanitized": {"()": SanitizedFormatter, "fmt": "%(asctime)s %(levelname)s %(name)s"}},
    "handlers": {"stderr": {"class": "logging.StreamHandler", "formatter": "sanitized"}},
    "root": {"handlers": ["stderr"], "level": "WARNING"},
    "loggers": {
        "gunicorn.error": {"handlers": ["stderr"], "level": "WARNING", "propagate": False},
        "gunicorn.access": {"handlers": ["stderr"], "level": "CRITICAL", "propagate": False},
    },
}
