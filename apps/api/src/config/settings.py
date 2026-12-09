"""Django settings. Every value is driven by environment variables (see .env.example)."""

from __future__ import annotations

import os
from pathlib import Path

from core.env import env_bool, env_int, env_list, env_str
from core.static import add_headers

API_DIR = Path(__file__).resolve().parents[2]  # apps/api
REPO_DIR = API_DIR.parents[1]

DEBUG = env_bool("DEBUG", default=False)
SECRET_KEY = env_str("DJANGO_SECRET_KEY", default="dev-insecure-key" if DEBUG else "")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be set when DEBUG is off.")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", default=[])
# Render names the service's public host at runtime (design doc §18), so a deploy from the
# blueprint needs no hand-written host settings.
_render_host = env_str("RENDER_EXTERNAL_HOSTNAME", default="")
if _render_host:
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, _render_host]
    CSRF_TRUSTED_ORIGINS = [*CSRF_TRUSTED_ORIGINS, f"https://{_render_host}"]

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
]

MIDDLEWARE = [
    "core.middleware.HealthCheckMiddleware",  # first: probes skip the host and HTTPS checks
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "core.middleware.RequestContextMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# No persistence: trips are computed per request (design doc D-12).
DATABASES: dict[str, dict[str, str]] = {}

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    }
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True

# --- Static files: the built React app is served by WhiteNoise from one origin ---
WEB_DIST_DIR = Path(env_str("WEB_DIST_DIR", default=str(REPO_DIR / "apps" / "web" / "dist")))
STATIC_URL = "/static/"
STATIC_ROOT = API_DIR / "staticfiles"
WHITENOISE_ROOT = WEB_DIST_DIR if WEB_DIST_DIR.is_dir() else None
WHITENOISE_MAX_AGE = 3600
# Vite names hashed files `name-<8 char hash>.ext`; WhiteNoise matches the URL ("/assets/…").
WHITENOISE_IMMUTABLE_FILE_TEST = r"^/assets/.+-[0-9A-Za-z_-]{8}\.(js|css|woff2?|png|svg)$"
WHITENOISE_ADD_HEADERS_FUNCTION = add_headers

# --- Cache: in-process by default, Redis when REDIS_URL is set ---
_redis_url = env_str("REDIS_URL", default="")
CACHES = {
    "default": (
        {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": _redis_url}
        if _redis_url
        else {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "OPTIONS": {"MAX_ENTRIES": 5000},
        }
    )
}

# --- REST framework ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "core.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "plan": env_str("RATE_LIMIT_PLAN", default="20/min"),
        "heatmap": env_str("RATE_LIMIT_HEATMAP", default="30/min"),
        "geocode": env_str("RATE_LIMIT_GEOCODE", default="60/min"),
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Weather-Aware Truck Routing API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # Used by both Factor.condition and Checkpoint.dominant: one shared TypeScript union.
    "ENUM_NAME_OVERRIDES": {"ConditionEnum": "modules.trips.serializers.CONDITION_CHOICES"},
}

# --- CORS: only needed for the Vite dev server; production is same-origin ---
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", default=[])
CORS_URLS_REGEX = r"^/api/.*$"

# --- Security (production) ---
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", default=True)
    SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", default=3600)

# --- Domain configuration (design doc §11.4) ---
PROVIDERS = {
    "VALHALLA_URL": env_str("VALHALLA_URL", default="https://valhalla1.openstreetmap.de"),
    "OSRM_URL": env_str("OSRM_URL", default="https://router.project-osrm.org"),
    "OPEN_METEO_URL": env_str("OPEN_METEO_URL", default="https://api.open-meteo.com"),
    "OPEN_METEO_API_KEY": env_str("OPEN_METEO_API_KEY", default=""),
    "PHOTON_URL": env_str("PHOTON_URL", default="https://photon.komoot.io"),
    "NOMINATIM_URL": env_str("NOMINATIM_URL", default="https://nominatim.openstreetmap.org"),
    "OPEN_METEO_GEOCODING_URL": env_str(
        "OPEN_METEO_GEOCODING_URL", default="https://geocoding-api.open-meteo.com"
    ),
    # Optional street search while Photon is failing (free key, 3,000 requests a day).
    "GEOAPIFY_URL": env_str("GEOAPIFY_URL", default="https://api.geoapify.com"),
    "GEOAPIFY_API_KEY": env_str("GEOAPIFY_API_KEY", default=""),
    "USER_AGENT": env_str(
        "UPSTREAM_USER_AGENT", default="weather-aware-truck-routing/1.0 (assessment demo)"
    ),
}
TRUCK = {
    "TARE_LB": env_int("TRUCK_TARE_LB", default=35_000),
    "MAX_MPH": env_int("TRUCK_MAX_MPH", default=65),
}
LIMITS = {
    "MAX_TRIP_MI": env_int("MAX_TRIP_MI", default=3_500),
    # Open-Meteo's free tier counts every location as one call, 600 per minute (§7.3).
    "HEATMAP_MAX_NODES": env_int("HEATMAP_MAX_NODES", default=200),
    "WEATHER_MAX_POINTS": env_int("WEATHER_MAX_POINTS", default=350),
}

# --- Logging ---
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.server": {"level": "WARNING"},
        # httpx logs every full request URL, query included: exact trip coordinates. Our own
        # api.upstream log records each call with locations rounded (design doc §7.5).
        "httpx": {"level": "WARNING"},
    },
}
