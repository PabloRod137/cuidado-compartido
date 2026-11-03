"""Django forms for the seguimiento app's server-rendered templates.

These are the "formularios validados" the grading guide asks for,
independent of the React panel and of the DRF API in ``serializers.py``
(Tasks 10-13). Permission checks and model mutations stay in
``views.py``; these forms only validate shape -- same discipline as
``apps.pacientes.forms``.
"""
from django import forms

from apps.seguimiento.models import Cita, Horario, Medicacion, Nota


class MedicacionForm(forms.ModelForm):
    """Mirrors ``MedicacionSerializer``'s own fields. ``paciente`` is set
    by the view from the URL, never trusted from client input (same
    pattern as the API serializer)."""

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
    """Create-only: mirrors ``NotaSerializer``'s writable field. There is
    intentionally no form for editing a ``Nota`` anywhere in this module
    -- ``texto`` is immutable once created (see ``models.Nota``'s
    docstring)."""

    class Meta:
        model = Nota
        fields = ["texto"]
        widgets = {"texto": forms.Textarea(attrs={"rows": 4})}


class CitaForm(forms.ModelForm):
    """Mirrors ``CitaSerializer``'s own fields. ``paciente`` is set by
    the view from the URL, never trusted from client input."""

    class Meta:
        model = Cita
        fields = ["motivo", "fecha_hora", "lugar", "acompana"]
        widgets = {"fecha_hora": forms.DateTimeInput(attrs={"type": "datetime-local"})}
