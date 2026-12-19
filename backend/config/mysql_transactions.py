import time
from contextlib import contextmanager
from functools import wraps

from django.db import OperationalError, connection, transaction


TRANSIENT_LOCK_ERRORS = {1205, 1213}


@contextmanager
def _lock_budget():
    with connection.cursor() as cursor:
        cursor.execute("SELECT @@SESSION.innodb_lock_wait_timeout")
        previous = cursor.fetchone()[0]
        cursor.execute("SET SESSION innodb_lock_wait_timeout = 1")
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION innodb_lock_wait_timeout = %s", [previous])


def mysql_transaction(busy_error, *, durable=True):
    def decorate(operation):
        @wraps(operation)
        def run(*args, **kwargs):
            if not durable and connection.in_atomic_block:
                # A caller-owned transaction must decide whether to retry the whole unit.
                with transaction.atomic():
                    return operation(*args, **kwargs)
            with _lock_budget():
                for delay in (0.05, 0.15, None):
                    try:
                        with transaction.atomic(durable=durable):
                            return operation(*args, **kwargs)
                    except OperationalError as error:
                        if not error.args or error.args[0] not in TRANSIENT_LOCK_ERRORS:
                            raise
                        if delay is None:
                            raise busy_error() from None
                        time.sleep(delay)
        return run
    return decorate
