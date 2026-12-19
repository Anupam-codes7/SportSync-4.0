from django.conf import settings


def production_workflows_enabled():
    return (not settings.DEBUG and settings.IDENTITY_PRODUCTION_ENABLED
            and settings.PRODUCTION_WORKFLOWS_ENABLED)


def workflows_enabled():
    return settings.IDENTITY_LOCAL_ENABLED or production_workflows_enabled()


def synthetic_data_visible():
    return settings.IDENTITY_LOCAL_ENABLED or (
        production_workflows_enabled() and settings.PRODUCTION_DEMO_DATA_ENABLED
    )
