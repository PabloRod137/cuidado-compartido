"""Server-rendered (template-based) views for the seguimiento app.

These are a SEPARATE, parallel surface to `views_api.py` (the DRF API
from Tasks 10-13): the "formularios validados" the grading guide
requires, independent of the React panel. They call the same model
operations as the API views and reuse the SAME domain permission
functions from `apps.pacientes.permissions` (`es_principal`,
`es_cuidador`, `puede_registrar`) -- never a reimplementation of the
role logic, matching Task 16's `PacienteEsPrincipalMixin` discipline.

Per spec §5's permission matrix (mirrored exactly from `views_api.py`):
- Medicación/horarios CRUD: principal cuidador only.
- Notas: create-only for any active cuidador or an autonomous patient
  (`puede_registrar`) -- there is intentionally no edit view at all,
  not even a hidden one, since `Nota.texto` is immutable once created.
- Citas CRUD: any active cuidador (principal or secundario), never the
  patient themself, even when `puede_autogestionarse`.
"""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import CreateView, TemplateView, UpdateView, View

from apps.pacientes.models import Paciente
from apps.pacientes.permissions import es_cuidador, es_principal, puede_registrar
from apps.seguimiento.forms import CitaForm, HorarioFormSet, MedicacionForm, NotaForm
from apps.seguimiento.models import Cita, Medicacion, Nota


# -- Permission mixins --------------------------------------------------------
#
# Split in two halves that compose via multiple inheritance:
#   - a "paciente resolver" mixin (how to find the relevant `Paciente`
#     from the URL -- directly via a `pk` kwarg, or indirectly via a
#     related object), and
#   - a "domain check" mixin (which function from `permissions.py`
#     decides access for this `Paciente`).
# This keeps every permission decision a direct call into
# `apps.pacientes.permissions`, never a reimplementation.


class PacienteEnPkMixin:
    """Resolves the `Paciente` directly from the `pk` URL kwarg."""

    def get_paciente(self):
        if not hasattr(self, "_paciente"):
            self._paciente = get_object_or_404(Paciente, pk=self.kwargs["pk"])
        return self._paciente


class MedicacionObjetoMixin:
    """Resolves the `Medicacion` from the `pk` URL kwarg, and the
    `Paciente` from it. Also serves as `UpdateView.get_object`."""

    def get_medicacion(self):
        if not hasattr(self, "_medicacion"):
            self._medicacion = get_object_or_404(Medicacion, pk=self.kwargs["pk"])
        return self._medicacion

    def get_object(self, queryset=None):
        return self.get_medicacion()

    def get_paciente(self):
        return self.get_medicacion().paciente


class CitaObjetoMixin:
    """Resolves the `Cita` from the `pk` URL kwarg, and the `Paciente`
    from it. Also serves as `UpdateView.get_object`."""

    def get_cita(self):
        if not hasattr(self, "_cita"):
            self._cita = get_object_or_404(Cita, pk=self.kwargs["pk"])
        return self._cita

    def get_object(self, queryset=None):
        return self.get_cita()

    def get_paciente(self):
        return self.get_cita().paciente


class BaseAccesoPacienteMixin(UserPassesTestMixin):
    """Denies anonymous users (handled by `LoginRequiredMixin`, used
    alongside this one) and otherwise delegates to `tiene_permiso`,
    which subclasses define as a direct call into
    `apps.pacientes.permissions`."""

    def test_func(self):
        if not self.request.user.is_authenticated:
            return False
        return self.tiene_permiso(self.request.user, self.get_paciente())


class EsPrincipalMixin(BaseAccesoPacienteMixin):
    """Principal cuidador only -- medicación/horarios CRUD."""

    def tiene_permiso(self, user, paciente):
        return es_principal(user, paciente)


class EsCuidadorMixin(BaseAccesoPacienteMixin):
    """Any active cuidador (principal or secundario), never the patient
    themself -- citas CRUD."""

    def tiene_permiso(self, user, paciente):
        return es_cuidador(user, paciente)


class PuedeRegistrarMixin(BaseAccesoPacienteMixin):
    """Any active cuidador, or an autonomous patient -- creating a
    nota."""

    def tiene_permiso(self, user, paciente):
        return puede_registrar(user, paciente)


class EsCuidadorDelPacienteMixin(BaseAccesoPacienteMixin):
    """Any active cuidador, or the patient themself -- read access to
    the aggregate lists view."""

    def tiene_permiso(self, user, paciente):
        return es_cuidador(user, paciente) or paciente.usuario_id == user.id


class RequierePacienteActivoMixin:
    """Mixin for CREATE views only: additionally requires the patient to
    not be archived (`Paciente.activo=False`), on top of whatever role
    check the other permission mixin already enforces.

    Must come BEFORE the role mixin in the class's base list so that
    `self.tiene_permiso` resolves here first; `super().tiene_permiso(...)`
    then calls through to the role mixin's own check via the normal MRO.
    Mirrors the API's `PacienteActivo` permission class
    (`apps.pacientes.api_permissions`), composed the same way, on the
    same create-only endpoints -- never on update/delete or read views,
    so archiving a patient never takes away read access to their
    existing history.
    """

    def tiene_permiso(self, user, paciente):
        return paciente.activo and super().tiene_permiso(user, paciente)


# -- Medicación/horarios (principal only) ------------------------------------


class MedicacionFormMixin:
    """Shared context/form-valid logic for create and update: both
    render the same template with a `MedicacionForm` plus a nested
    `HorarioFormSet`, matching the API's nested-write behaviour in
    `MedicacionSerializer`."""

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
        # Wrapped in a transaction: the formset's deletions (below, via
        # `horario_formset.save()`) can raise `ProtectedError` for a
        # `Horario` that still has `RegistroToma` history, AFTER
        # `form.save()` has already written this medicación's other
        # field changes (e.g. `dosis`). Without this, that partial write
        # would commit even though the horario change failed.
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
    """POST-only delete, matching `views_api.MedicacionDetailView.delete`
    (including the same `ProtectedError` -> friendly-message handling
    when the medicación still has horarios)."""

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
        return redirect(reverse("seguimiento:listas", args=[self.get_paciente().pk]))


# -- Citas (any active cuidador, never the patient) --------------------------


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
    """POST-only delete, matching `views_api.CitaDetailView.delete`."""

    def post(self, request, *args, **kwargs):
        cita = self.get_cita()
        paciente = cita.paciente
        cita.delete()
        messages.success(request, "Cita eliminada.")
        return redirect(reverse("seguimiento:listas", args=[paciente.pk]))


# -- Aggregate read-only lists (any active cuidador, or the patient) --------


class SeguimientoListasView(
    LoginRequiredMixin, PacienteEnPkMixin, EsCuidadorDelPacienteMixin, TemplateView
):
    """Shows, for one patient, the medicaciones (with horarios), notas
    (soft-deleted ones excluded) and citas together -- the read surface
    every CRUD form above links back to."""

    template_name = "seguimiento/listas.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        paciente = self.get_paciente()
        context["paciente"] = paciente
        context["medicaciones"] = Medicacion.objects.filter(
            paciente=paciente
        ).prefetch_related("horarios")
        context["notas"] = Nota.objects.filter(
            paciente=paciente, eliminada=False
        ).order_by("-creado_en")
        context["citas"] = Cita.objects.filter(paciente=paciente)
        context["puede_gestionar_medicacion"] = es_principal(
            self.request.user, paciente
        )
        context["puede_gestionar_citas"] = es_cuidador(self.request.user, paciente)
        context["puede_registrar_nota"] = puede_registrar(self.request.user, paciente)
        return context
