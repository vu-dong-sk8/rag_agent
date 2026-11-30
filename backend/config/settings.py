"""Django settings for TechZone backend."""

import os
from hmac import compare_digest
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from dotenv import dotenv_values, load_dotenv
from rest_framework.permissions import BasePermission

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", str(PROJECT_ROOT / "data"))).resolve()
MEDIA_ROOT = DATA_DIR / "media"
_index_path = Path(os.getenv("FAISS_INDEX_PATH") or DATA_DIR / "index")
FAISS_INDEX_PATH = (BASE_DIR / _index_path).resolve()
ADMIN_API_TOKEN = os.getenv("ADMIN_API_TOKEN", "")
FRONTEND_URL = os.getenv("FRONTEND_URL") or "http://localhost:8501"

SECRET_KEY = os.getenv("SECRET_KEY", "django-insecure-change-me-in-production")
_debug_value = (os.getenv("DJANGO_DEBUG") or os.getenv("DEBUG", "")).lower()
if _debug_value not in {"true", "false", "1", "0", "yes", "no"}:
    _debug_value = (dotenv_values(PROJECT_ROOT / ".env").get("DEBUG") or "True").lower()
DEBUG = _debug_value in {"true", "1", "yes"}
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "apps.products.apps.ProductsConfig",
    "apps.orders.apps.OrdersConfig",
    "apps.tickets.apps.TicketsConfig",
    "apps.knowledge.apps.KnowledgeConfig",
    "apps.chat.apps.ChatConfig",
    "apps.analytics.apps.AnalyticsConfig",
    "etl",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501"
    ).split(",")
    if origin.strip()
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


def parse_database_url(database_url: str) -> dict[str, object]:
    """Parse DATABASE_URL into a Django DATABASES['default'] dict."""
    if not database_url or database_url.startswith("sqlite"):
        raw_path = database_url.replace("sqlite:///", "", 1) if database_url else "db.sqlite3"
        if raw_path == ":memory:":
            return {"ENGINE": "django.db.backends.sqlite3", "NAME": raw_path}
        db_path = Path(raw_path)
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": db_path,
        }

    parsed = urlparse(database_url)
    if parsed.scheme in ("postgres", "postgresql"):
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed.path.lstrip("/")),
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": parsed.hostname or "localhost",
            "PORT": str(parsed.port or 5432),
            "OPTIONS": {key: values[-1] for key, values in parse_qs(parsed.query).items()},
        }

    raise ValueError(f"Unsupported DATABASE_URL scheme: {parsed.scheme}")


DATABASES = {
    "default": parse_database_url(os.getenv("DATABASE_URL", "sqlite:///db.sqlite3")),
}

class StaffApiPermission(BasePermission):
    """Protect management endpoints outside local development."""

    message = "Cần mã truy cập dành cho nhân viên."

    # Pylance infers Literal[True] from DRF's default permission implementation.
    def has_permission(self, request, view) -> bool:  # pyright: ignore[reportIncompatibleMethodOverride]
        from django.conf import settings

        if not settings.ADMIN_API_TOKEN:
            return settings.DEBUG
        supplied = request.headers.get("Authorization", "")
        return compare_digest(supplied.encode(), f"Bearer {settings.ADMIN_API_TOKEN}".encode())


def api_exception_handler(exc, context):
    """Translate a concurrent constraint conflict into a JSON response."""
    from django.db import IntegrityError
    from rest_framework.response import Response
    from rest_framework.views import exception_handler

    if isinstance(exc, IntegrityError):
        return Response({"detail": "Dữ liệu xung đột với bản ghi hiện có."}, status=409)
    return exception_handler(exc, context)


REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["config.settings.StaffApiPermission"],
    "EXCEPTION_HANDLER": "config.settings.api_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

FILE_UPLOAD_PERMISSIONS = 0o640

LANGUAGE_CODE = "vi"
TIME_ZONE = "Asia/Ho_Chi_Minh"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "[%(asctime)s] %(levelname)s %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": os.getenv("LOG_LEVEL", "INFO"),
    },
}
