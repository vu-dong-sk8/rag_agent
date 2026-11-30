"""Read-only analytics endpoints."""

from django.urls import path

from .views import analytics

urlpatterns = [path("<slug:metric>/", analytics, name="analytics")]
