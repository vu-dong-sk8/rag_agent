"""Smoke tests for backend health check endpoint."""

import os
import sys
from pathlib import Path

import django
from django.test import Client, override_settings

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()


def test_health_endpoint_returns_ok() -> None:
    """GET /api/health/ should return HTTP 200 and status='ok'."""
    client = Client()
    response = client.get("/api/health/")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@override_settings(FRONTEND_URL="https://techzone.example")
def test_backend_root_redirects_to_frontend() -> None:
    """GET / should redirect to the configured TechZone interface."""
    response = Client().get("/")
    assert response.status_code == 302
    assert response["Location"] == "https://techzone.example"
