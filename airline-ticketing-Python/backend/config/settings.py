"""Django settings for airline-ticketing-m0.

Milestone 0 goal:
- Project skeleton that boots via Docker Compose
- Postgres + Redis connectivity
- DRF enabled (for CRUD scaffolding)
- Basic domain tables: Airport / Route / Aircraft / SeatLayout / Flight / FlightInstance
- Member + Passenger minimal auth (token header compatible with the provided 12306 demo)

This is intentionally a "good-enough" dev setup. Harden later.
"""

from __future__ import annotations

import os
from pathlib import Path

from corsheaders.defaults import default_headers


BASE_DIR = Path(__file__).resolve().parent.parent


def _env(key: str, default: str | None = None) -> str | None:
    return os.environ.get(key, default)


# SECURITY
SECRET_KEY = _env("DJANGO_SECRET_KEY", "dev-insecure-change-me")
DEBUG = _env("DJANGO_DEBUG", "1") == "1"

_raw_hosts = (_env("DJANGO_ALLOWED_HOSTS", "*") or "").strip()
if _raw_hosts == "*":
    ALLOWED_HOSTS = ["*"]
else:
    ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(",") if h.strip()]


# APPLICATIONS
INSTALLED_APPS = [
    # Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # Third-party
    "rest_framework",
    "corsheaders",

    # Local
    "apps.member",
    "apps.supply",
    "apps.shopping",
    "apps.offers",
    "apps.inventory",
    "apps.orders",
    "apps.servicing",
    "apps.journey",
    "apps.pricing",
    "apps.agent",
    "apps.ops",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.PrometheusMetricsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# DATABASE
DB_ENGINE = (_env("DB_ENGINE", "postgres") or "postgres").lower()
if DB_ENGINE in {"postgres", "postgresql"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": _env("POSTGRES_DB", "airline"),
            "USER": _env("POSTGRES_USER", "airline"),
            "PASSWORD": _env("POSTGRES_PASSWORD", "airline"),
            "HOST": _env("POSTGRES_HOST", "localhost"),
            "PORT": _env("POSTGRES_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


# PASSWORDS (keep Django defaults for now)
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# I18N
LANGUAGE_CODE = _env("DJANGO_LANGUAGE_CODE", "zh-hans")
TIME_ZONE = _env("DJANGO_TIME_ZONE", "UTC")
USE_I18N = True
USE_TZ = True


# STATIC
STATIC_URL = "static/"


# DEFAULT PK
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# CORS (dev)
CORS_ALLOW_ALL_ORIGINS = _env("CORS_ALLOW_ALL_ORIGINS", "1") == "1"
CORS_ALLOW_HEADERS = [*default_headers, "token", "x-ops-token", "ops-token"]


# CACHE
# Milestone 0 goal is to run easily both:
# - with Docker Compose (Redis enabled)
# - locally (no Redis required)
REDIS_CACHE_URL = _env("REDIS_CACHE_URL", "")
if REDIS_CACHE_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_CACHE_URL,
            "TIMEOUT": 60,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "airline-ticketing-m0",
            "TIMEOUT": 60,
        }
    }


# CELERY
CELERY_BROKER_URL = _env("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = _env("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE


# Flight search cache (Milestone 1)
FLIGHT_SEARCH_CACHE_TTL_SECONDS = int(_env("FLIGHT_SEARCH_CACHE_TTL_SECONDS", "15") or "15")
FLIGHT_SEARCH_CACHE_LOCK_SECONDS = int(_env("FLIGHT_SEARCH_CACHE_LOCK_SECONDS", "5") or "5")
FLIGHT_SEARCH_CACHE_POLL_RETRIES = int(_env("FLIGHT_SEARCH_CACHE_POLL_RETRIES", "3") or "3")
FLIGHT_SEARCH_CACHE_POLL_INTERVAL_MS = int(_env("FLIGHT_SEARCH_CACHE_POLL_INTERVAL_MS", "75") or "75")



# Demand / offer tuning (Milestone 2)
SEARCH_HEAT_TTL_SECONDS = int(_env("SEARCH_HEAT_TTL_SECONDS", "21600") or "21600")
OFFER_QUOTE_TTL_SECONDS = int(_env("OFFER_QUOTE_TTL_SECONDS", "600") or "600")
OFFER_DEFAULT_CURRENCY = _env("OFFER_DEFAULT_CURRENCY", "CNY") or "CNY"


# Hold / inventory (Milestone 3)
HOLD_BACKEND = (_env("HOLD_BACKEND", "auto") or "auto").lower()
HOLD_REDIS_URL = _env("HOLD_REDIS_URL", REDIS_CACHE_URL or CELERY_BROKER_URL or "") or ""
HOLD_TTL_SECONDS = int(_env("HOLD_TTL_SECONDS", "900") or "900")

# Order / payment / ticketing (Milestone 4)
ORDER_DEFAULT_PAYMENT_PROVIDER = (_env("ORDER_DEFAULT_PAYMENT_PROVIDER", "MOCK_PAY") or "MOCK_PAY").upper()
ORDER_PAYMENT_INTENT_TTL_SECONDS = int(_env("ORDER_PAYMENT_INTENT_TTL_SECONDS", "900") or "900")
ORDER_TICKETING_INLINE_FALLBACK = _env("ORDER_TICKETING_INLINE_FALLBACK", "1") == "1"

CELERY_TASK_ALWAYS_EAGER = _env("CELERY_TASK_ALWAYS_EAGER", "0") == "1"
CELERY_TASK_EAGER_PROPAGATES = _env("CELERY_TASK_EAGER_PROPAGATES", "1") == "1"


# Journey / check-in / baggage / seat (Milestone 6)
JOURNEY_CHECKIN_OPEN_HOURS = int(_env("JOURNEY_CHECKIN_OPEN_HOURS", "48") or "48")
JOURNEY_CHECKIN_CLOSE_MINUTES = int(_env("JOURNEY_CHECKIN_CLOSE_MINUTES", "45") or "45")


# Pricing ML V2 (Milestone 7)
PRICING_ENABLE_ML = _env("PRICING_ENABLE_ML", "1") == "1"
PRICING_MODEL_DIR = _env("PRICING_MODEL_DIR", str(BASE_DIR / "runtime" / "pricing_models"))
PRICING_MIN_TRAIN_ROWS = int(_env("PRICING_MIN_TRAIN_ROWS", "120") or "120")
PRICING_ONLINE_SIGNAL_TTL_SECONDS = int(_env("PRICING_ONLINE_SIGNAL_TTL_SECONDS", "30") or "30")

# Agent workflow (Milestone 8)
AGENT_DEFAULT_SESSION_TITLE = _env("AGENT_DEFAULT_SESSION_TITLE", "Booking Assistant") or "Booking Assistant"

# Monitoring / observability (Milestone 9)
METRICS_PATH = _env("METRICS_PATH", "/metrics") or "/metrics"

# APP JWT (compatible idea with the provided Java demo: token header + HMAC)
APP_JWT_SECRET = _env("APP_JWT_SECRET", "dev-jwt-secret-change-me")
APP_JWT_EXPIRE_HOURS = int(_env("APP_JWT_EXPIRE_HOURS", "24") or "24")
APP_OPS_JWT_SECRET = _env("APP_OPS_JWT_SECRET", APP_JWT_SECRET) or APP_JWT_SECRET
APP_OPS_JWT_EXPIRE_HOURS = int(_env("APP_OPS_JWT_EXPIRE_HOURS", "12") or "12")
OPS_DEFAULT_ADMIN_USERNAME = _env("OPS_DEFAULT_ADMIN_USERNAME", "admin") or "admin"
OPS_DEFAULT_ADMIN_PASSWORD = _env("OPS_DEFAULT_ADMIN_PASSWORD", "admin123") or "admin123"
OPS_DEFAULT_ADMIN_DISPLAY_NAME = _env("OPS_DEFAULT_ADMIN_DISPLAY_NAME", "运营管理员") or "运营管理员"
OPS_GRAFANA_URL = _env("OPS_GRAFANA_URL", "http://localhost:3000") or "http://localhost:3000"
OPS_PROMETHEUS_URL = _env("OPS_PROMETHEUS_URL", "http://localhost:9090") or "http://localhost:9090"
OPS_LOCUST_URL = _env("OPS_LOCUST_URL", "http://localhost:8089") or "http://localhost:8089"


# DRF
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "core.auth.MemberJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.AllowAny",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "core.exceptions.exception_handler",
}
