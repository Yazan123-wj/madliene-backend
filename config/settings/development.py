from .base import *  # noqa: F403

DEBUG = env.bool("DJANGO_DEBUG", default=True)  # noqa: F405
SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-only-insecure-change-me")  # noqa: F405
# The panel runs on plain http://localhost while developing.
PANEL_COOKIE_SECURE = env.bool("PANEL_COOKIE_SECURE", default=False)  # noqa: F405

REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}

LOGGING["loggers"]["apps"]["level"] = "DEBUG"  # noqa: F405
