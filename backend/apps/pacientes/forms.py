"""Formularios de Django para las plantillas de la app pacientes.

Son los "formularios validados" que pide la guía del máster,
independientes del panel de React y de la API de DRF en
``serializers.py``. La validación aquí refleja las mismas reglas que
ese módulo -- mismas comprobaciones de longitud y de nombre único --
porque las dos superficies acaban haciendo las mismas operaciones sobre
el dominio. Los permisos y los cambios en el modelo se quedan en
``views.py``; estos formularios solo validan la forma de los datos.
"""
from django import forms
from django.contrib.auth import get_user_model

from apps.pacientes.models import Paciente

User = get_user_model()


def _validar_username_disponible(username):
    """Comparte la comprobación de "nombre de usuario libre" entre
    `PacienteCreateForm` y `CuidadorInviteForm`, que dan de alta cuentas
    nuevas por dos caminos distintos con la misma regla."""
    if User.objects.filter(username=username).exists():
        raise forms.ValidationError("Ya existe un usuario con ese nombre.")
    return username


class PacienteCreateForm(forms.ModelForm):
    """Da de alta a un paciente nuevo junto con un ``User`` recién creado
    con el que podrá iniciar sesión.

    El paciente es una persona distinta del principal que rellena el
    formulario (ver ``PacienteCreateSerializer`` en la API), así que
    siempre se piden credenciales de acceso aparte para el paciente --
    nunca se reutiliza la cuenta de quien lo está dando de alta.
    """

    username = forms.CharField(max_length=150, label="Usuario del paciente")
    password = forms.CharField(
        min_length=8, widget=forms.PasswordInput, label="Contraseña del paciente"
    )

    class Meta:
        model = Paciente
        fields = [
            "nombre",
            "fecha_nacimiento",
            "condiciones_cronicas",
            "puede_autogestionarse",
        ]
        widgets = {"fecha_nacimiento": forms.DateInput(attrs={"type": "date"})}

    field_order = [
        "nombre",
        "fecha_nacimiento",
        "condiciones_cronicas",
        "puede_autogestionarse",
        "username",
        "password",
    ]

    def clean_username(self):
        return _validar_username_disponible(self.cleaned_data["username"])


class CuidadorInviteForm(forms.Form):
    """Invita a un cuidador secundario: crea su propia cuenta ``User``
    (equivalente en plantilla de ``InvitarCuidadorSerializer``)."""

    username = forms.CharField(max_length=150, label="Usuario del cuidador")
    password = forms.CharField(min_length=8, widget=forms.PasswordInput, label="Contraseña")

    def clean_username(self):
        return _validar_username_disponible(self.cleaned_data["username"])


class AutonomiaForm(forms.Form):
    """Equivalente en plantilla de ``AutonomiaSerializer``: un único
    campo booleano."""

    puede_autogestionarse = forms.BooleanField(
        required=False, label="El paciente puede autogestionarse"
    )
