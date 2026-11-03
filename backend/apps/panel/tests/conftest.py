"""Shared pytest fixtures for apps.panel tests.

Mirrors apps/pacientes/tests/conftest.py and apps/seguimiento/tests/conftest.py
-- fixtures aren't visible across sibling apps' test directories, so each
app's tests/ gets its own copy.
"""
import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    """A DRF APIClient for exercising the real, URL-routed API views."""
    return APIClient()
