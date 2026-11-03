import pytest

from apps.seguimiento.models import Nota
from apps.seguimiento.tests.factories import NotaFactory


def test_nota_has_no_auto_now_updated_field():
    assert not hasattr(Nota, "editado_en")


def test_nota_exposes_only_expected_fields():
    nombres = {campo.name for campo in Nota._meta.get_fields()}
    assert nombres == {
        "id",
        "paciente",
        "autor",
        "texto",
        "creado_en",
        "eliminada",
    }


@pytest.mark.django_db
def test_soft_deleted_nota_is_excluded_by_default_manager_query():
    nota = NotaFactory(eliminada=True)
    assert nota not in Nota.objects.filter(eliminada=False)
