"""Fixtures de pytest compartidas para los tests de apps.seguimiento.

Es un calco de apps/pacientes/tests/conftest.py -- las fixtures no se ven
entre los directorios de tests de apps hermanas, así que cada tests/ de
cada app necesita su propia copia.
"""
import pytest
from rest_framework.test import APIClient, APIRequestFactory


@pytest.fixture
def api_rf():
    """Un APIRequestFactory de DRF, para construir peticiones que se pasan
    directamente al has_object_permission de las clases de permisos (no
    hace falta enrutado por URL)."""
    return APIRequestFactory()


@pytest.fixture
def api_client():
    """Un APIClient de DRF para probar de verdad las vistas de la API con
    su enrutado por URL."""
    return APIClient()
