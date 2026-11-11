"""Vistas con plantillas de Django (renderizadas en el servidor) para
la app seguimiento.

Esto es una superficie SEPARADA y paralela a `views_api.py` (la API de
DRF): son los "formularios validados" que pide la guía del máster,
independientes del panel de React. Llaman a las mismas operaciones
sobre los modelos que las vistas de la API, y reutilizan EXACTAMENTE
las mismas funciones de permisos de `apps.pacientes.permissions`
(`es_principal`, `es_cuidador`, `puede_registrar`) -- nunca se vuelve a
escribir esa lógica de roles aquí, mismo criterio que
`PacienteEsPrincipalMixin`.

Según la matriz de permisos del apartado 5 de la memoria (calcada de
`views_api.py`):
- CRUD de medicación/horarios: solo el cuidador principal.
- Notas: solo se pueden crear (cualquier cuidador activo, o un
  paciente autónomo vía `puede_registrar`) -- a propósito no existe
  ninguna vista de edición, ni siquiera oculta, porque `Nota.texto` es
  inmutable una vez creada.
- CRUD de citas: cualquier cuidador activo (principal o secundario),
  nunca el propio paciente, aunque tenga `puede_autogestionarse`.
"""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse
from django.views.generic import CreateView, TemplateView, UpdateView, View

from apps.pacientes.mixins import (
    EsCuidadorDelPacienteMixin,
    EsCuidadorMixin,
    EsPrincipalMixin,
    PacienteEnPkMixin,
    PuedeRegistrarMixin,
    RequierePacienteActivoMixin,
)
from apps.pacientes.permissions import es_cuidador, es_principal, puede_registrar
from apps.seguimiento import services
from apps.seguimiento.forms import CitaForm, HorarioFormSet, MedicacionForm, NotaForm
from apps.seguimiento.models import Cita, Medicacion, Nota

# Los mixins de permisos (PacienteEnPkMixin, EsPrincipalMixin,
# EsCuidadorMixin, PuedeRegistrarMixin, EsCuidadorDelPacienteMixin,
# RequierePacienteActivoMixin) viven en apps.pacientes.mixins: son
# genéricos, no tienen nada de "seguimiento" en sí, y apps.panel.views
# también los necesita -- antes estaban duplicados a mano en los dos
# sitios. Aquí solo se quedan los mixins que SÍ son específicos de esta
# app, porque resuelven el Paciente a partir de un objeto propio de
# seguimiento (una Medicacion o una Cita).


class MedicacionObjetoMixin:
    """Resuelve la `Medicacion` a partir del `pk` de la URL, y el
    `Paciente` a partir de ella. También hace de `get_object` para las
    vistas tipo `UpdateView`."""

    def get_medicacion(self):
        if not hasattr(self, "_medicacion"):
            self._medicacion = get_object_or_404(Medicacion, pk=self.kwargs["pk"])
        return self._medicacion

    def get_object(self, queryset=None):
        return self.get_medicacion()

    def get_paciente(self):
        return self.get_medicacion().paciente


class CitaObjetoMixin:
    """Resuelve la `Cita` a partir del `pk` de la URL, y el `Paciente`
    a partir de ella. También hace de `get_object` para las vistas tipo
    `UpdateView`."""

    def get_cita(self):
        if not hasattr(self, "_cita"):
            self._cita = get_object_or_404(Cita, pk=self.kwargs["pk"])
        return self._cita

    def get_object(self, queryset=None):
        return self.get_cita()

    def get_paciente(self):
        return self.get_cita().paciente


# -- Medicación/horarios (principal only) ------------------------------------


class MedicacionFormMixin:
    """Lógica compartida de contexto/form_valid entre crear y editar:
    las dos renderizan la misma plantilla con un `MedicacionForm` más
    un `HorarioFormSet` anidado, igual que `MedicacionSerializer` hace
    con la escritura anidada en la API."""

    form_class = MedicacionForm
    template_name = "seguimiento/medicacion_form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["paciente"] = self.get_paciente()
        if "horario_formset" not in context:
            instance = getattr(self, "object", None)
            if self.request.method == "POST":
                context["horario_formset"] = HorarioFormSet(
                    self.request.POST, instance=instance
                )
            else:
                context["horario_formset"] = HorarioFormSet(instance=instance)
        return context

    def form_valid(self, form):
        form.instance.paciente = self.get_paciente()
        horario_formset = HorarioFormSet(self.request.POST, instance=form.instance)
        if not horario_formset.is_valid():
            return self.render_to_response(
                self.get_context_data(form=form, horario_formset=horario_formset)
            )
        # Va todo dentro de una transacción porque las bajas del
        # formset (más abajo, en `horario_formset.save()`) pueden
        # lanzar `ProtectedError` si algún `Horario` todavía tiene
        # historial de tomas, y eso pasa DESPUÉS de que `form.save()`
        # ya haya guardado el resto de cambios de la medicación (por
        # ejemplo, la `dosis`). Sin la transacción, esos cambios se
        # quedarían guardados aunque el cambio de horarios fallase --
        # exactamente el mismo problema que se resolvió en la API, aquí
        # replicado para la plantilla.
        try:
            with transaction.atomic():
                self.object = form.save()
                horario_formset.instance = self.object
                horario_formset.save()
        except ProtectedError:
            messages.error(
                self.request,
                "No se puede actualizar: uno de los horarios tiene "
                "registros de toma asociados.",
            )
            return self.render_to_response(
                self.get_context_data(form=form, horario_formset=horario_formset)
            )
        messages.success(self.request, f"Medicación {self.object.farmaco} guardada.")
        return redirect(reverse("seguimiento:listas", args=[self.get_paciente().pk]))


class MedicacionCreateView(
    LoginRequiredMixin,
    PacienteEnPkMixin,
    RequierePacienteActivoMixin,
    EsPrincipalMixin,
    MedicacionFormMixin,
    CreateView,
):
    model = Medicacion


class MedicacionUpdateView(
    LoginRequiredMixin,
    MedicacionObjetoMixin,
    EsPrincipalMixin,
    MedicacionFormMixin,
    UpdateView,
):
    model = Medicacion


class MedicacionDeleteView(
    LoginRequiredMixin, MedicacionObjetoMixin, EsPrincipalMixin, View
):
    """Borrado solo por POST, igual que
    `views_api.MedicacionDetailView.delete` (incluido el mismo manejo
    de `ProtectedError` -> mensaje claro cuando la medicación todavía
    tiene horarios asociados)."""

    def post(self, request, *args, **kwargs):
        medicacion = self.get_medicacion()
        paciente = medicacion.paciente
        try:
            medicacion.delete()
            messages.success(request, "Medicación eliminada.")
        except ProtectedError:
            messages.error(
                request, "No se puede eliminar: tiene horarios asociados."
            )
        return redirect(reverse("seguimiento:listas", args=[paciente.pk]))


# -- Notas (create-only; NO edit view anywhere) ------------------------------


class NotaCreateView(
    LoginRequiredMixin,
    PacienteEnPkMixin,
    RequierePacienteActivoMixin,
    PuedeRegistrarMixin,
    CreateView,
):
    model = Nota
    form_class = NotaForm
    template_name = "seguimiento/nota_form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["paciente"] = self.get_paciente()
        return context

    def form_valid(self, form):
        form.instance.paciente = self.get_paciente()
        form.instance.autor = self.request.user
        self.object = form.save()
        messages.success(self.request, "Nota registrada.")
        next_url = self.request.POST.get("next")
        if next_url and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={self.request.get_host()}
        ):
            return redirect(next_url)
        return redirect(reverse("seguimiento:listas", args=[self.get_paciente().pk]))


# -- Citas (cualquier cuidador activo, nunca el paciente) --------------------


class CitaCreateView(
    LoginRequiredMixin,
    PacienteEnPkMixin,
    RequierePacienteActivoMixin,
    EsCuidadorMixin,
    CreateView,
):
    model = Cita
    form_class = CitaForm
    template_name = "seguimiento/cita_form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["paciente"] = self.get_paciente()
        return context

    def form_valid(self, form):
        form.instance.paciente = self.get_paciente()
        self.object = form.save()
        messages.success(self.request, "Cita registrada.")
        return redirect(reverse("seguimiento:listas", args=[self.get_paciente().pk]))


class CitaUpdateView(
    LoginRequiredMixin, CitaObjetoMixin, EsCuidadorMixin, UpdateView
):
    model = Cita
    form_class = CitaForm
    template_name = "seguimiento/cita_form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["paciente"] = self.get_paciente()
        return context

    def form_valid(self, form):
        self.object = form.save()
        messages.success(self.request, "Cita actualizada.")
        return redirect(reverse("seguimiento:listas", args=[self.get_paciente().pk]))


class CitaDeleteView(LoginRequiredMixin, CitaObjetoMixin, EsCuidadorMixin, View):
    """Borrado solo por POST, igual que
    `views_api.CitaDetailView.delete`."""

    def post(self, request, *args, **kwargs):
        cita = self.get_cita()
        paciente = cita.paciente
        cita.delete()
        messages.success(request, "Cita eliminada.")
        return redirect(reverse("seguimiento:listas", args=[paciente.pk]))


# -- Listados agregados de solo lectura (cualquier cuidador activo, o el paciente) --


class SeguimientoListasView(
    LoginRequiredMixin, PacienteEnPkMixin, EsCuidadorDelPacienteMixin, TemplateView
):
    """Muestra, para un paciente, sus medicaciones (con horarios),
    notas (sin las dadas de baja lógica) y citas todo junto -- es la
    pantalla de lectura a la que vuelven todos los formularios CRUD de
    arriba."""

    template_name = "seguimiento/listas.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        paciente = self.get_paciente()
        context["paciente"] = paciente
        context["medicaciones"] = Medicacion.objects.filter(
            paciente=paciente
        ).prefetch_related("horarios")
        notas = Nota.objects.filter(paciente=paciente, eliminada=False).order_by(
            "-creado_en"
        )
        context["notas"] = services.filtrar_notas_por_fecha(
            notas, self.request.GET.get("desde"), self.request.GET.get("hasta")
        )
        context["citas"] = Cita.objects.filter(paciente=paciente)
        context["puede_gestionar_medicacion"] = es_principal(
            self.request.user, paciente
        )
        context["puede_gestionar_citas"] = es_cuidador(self.request.user, paciente)
        context["puede_registrar_nota"] = puede_registrar(self.request.user, paciente)
        return context
