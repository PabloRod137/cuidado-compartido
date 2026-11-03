"""Shared pytest fixtures for apps.seguimiento tests.

Mirrors apps/pacientes/tests/conftest.py -- fixtures aren't visible across
sibling apps' test directories, so each app's tests/ gets its own copy.
"""
import pytest
from rest_framework.test import APIClient, APIRequestFactory


@pytest.fixture
def api_rf():
    """A DRF APIRequestFactory, for building requests passed directly to
    permission classes' has_object_permission (no URL routing needed)."""
    return APIRequestFactory()


@pytest.fixture
def api_client():
    """A DRF APIClient for exercising the real, URL-routed API views."""
    return APIClient()
