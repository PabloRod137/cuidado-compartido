"""Formularios de Django para las plantillas de la app seguimiento.

Son los "formularios validados" que pide la guía del máster,
independientes del panel de React y de la API de DRF
(``serializers.py``). Los permisos y los cambios sobre los modelos se
quedan en ``views.py``; estos formularios solo validan la forma de los
datos -- mismo criterio que ``apps.pacientes.forms``.
"""
from django import forms

from apps.seguimiento.models import Cita, Horario, Medicacion, Nota


class MedicacionForm(forms.ModelForm):
    """Calca los mismos campos que ``MedicacionSerializer``.
    ``paciente`` lo pone la vista a partir de la URL, nunca se fía del
    dato que venga del cliente (mismo patrón que el serializer de la
    API)."""

    class Meta:
        model = Medicacion
        fields = ["farmaco", "dosis", "fecha_inicio", "fecha_fin", "activa"]
        widgets = {
            "fecha_inicio": forms.DateInput(attrs={"type": "date"}),
            "fecha_fin": forms.DateInput(attrs={"type": "date"}),
        }


class HorarioForm(forms.ModelForm):
    class Meta:
        model = Horario
        fields = ["hora"]
        widgets = {"hora": forms.TimeInput(attrs={"type": "time"})}


HorarioFormSet = forms.inlineformset_factory(
    Medicacion,
    Horario,
    form=HorarioForm,
    extra=1,
    can_delete=True,
)


class NotaForm(forms.ModelForm):
    """Solo para crear: calca el único campo escribible de
    ``NotaSerializer``. A propósito no hay ningún formulario para
    editar una ``Nota`` en todo este módulo -- ``texto`` es inmutable
    una vez creada (ver el docstring de ``models.Nota``)."""

    class Meta:
        model = Nota
        fields = ["texto"]
        widgets = {"texto": forms.Textarea(attrs={"rows": 4})}


class CitaForm(forms.ModelForm):
    """Calca los mismos campos que ``CitaSerializer``. ``paciente`` lo
    pone la vista a partir de la URL, nunca se fía del dato que venga
    del cliente."""

    class Meta:
        model = Cita
        fields = ["motivo", "fecha_hora", "lugar", "acompana"]
        widgets = {"fecha_hora": forms.DateTimeInput(attrs={"type": "datetime-local"})}
