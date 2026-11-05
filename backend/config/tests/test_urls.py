import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_root_redirects_to_mis_pacientes(client):
    resp = client.get("/")
    assert resp.status_code == 302
    assert resp.url == reverse("pacientes:mis-pacientes")


@pytest.mark.django_db
def test_root_redirect_then_follows_to_login_when_anonymous(client):
    # La vista de Mis pacientes exige sesion iniciada, asi que un usuario
    # anonimo que entra por "/" acaba en el login, no en un 404 ni en una
    # pagina vacia -- esto es justo lo que fallaba antes de este arreglo.
    resp = client.get("/", follow=True)
    assert resp.status_code == 200
    assert resp.redirect_chain[-1][0].startswith(reverse("login"))
