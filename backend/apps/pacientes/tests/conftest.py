"""Fixtures de pytest compartidas por los tests de apps.pacientes."""
import pytest
from rest_framework.test import APIClient, APIRequestFactory


@pytest.fixture
def api_rf():
    """Un APIRequestFactory de DRF, para construir requests que se pasan
    directamente al has_object_permission de las clases de permisos (sin
    necesidad de enrutado por URL)."""
    return APIRequestFactory()


@pytest.fixture
def api_client():
    """Un APIClient de DRF para probar las vistas reales de la API, con
    enrutado por URL de verdad."""
    return APIClient()
