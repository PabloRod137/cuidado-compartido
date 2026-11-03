"""Server-rendered (template-based) views for the panel app: the
printable "informe exportable" (Task 18).

This is a SEPARATE, parallel surface to `views_api.py`'s DRF
`PanelDiaView` -- same split as `apps.seguimiento.views` vs
`views_api.py`. It is a deliberately plain Django template with a
`@media print` stylesheet, not a server-generated PDF: this project
avoids WeasyPrint/reportlab/xhtml2pdf-style native dependencies on
purpose, for deployment reliability. "Exporting" the report means using
the browser's own Print / Save as PDF on this page.

The permission mixins below are the same structural pattern Tasks
16-17 established in `apps.seguimiento.views`
(`PacienteEnPkMixin` + a `UserPassesTestMixin` subclass that delegates
to `apps.pacientes.permissions`) -- never a reimplementation of the
role logic. Access here matches `EsCuidadorDelPacienteMixin` there:
any active cuidador, or the patient themself, since this is read-only,
informational access, not a write action.
"""
from datetime import timedelta

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.generic import TemplateView

from apps.pacientes.models import Paciente
from apps.pacientes.permissions import es_cuidador
from apps.panel.vite_assets import get_vite_assets
from apps.seguimiento import services
from apps.seguimiento.models import Nota


class PacienteEnPkMixin:
    """Resolves the `Paciente` directly from the `pk` URL kwarg."""

    def get_paciente(self):
        if not hasattr(self, "_paciente"):
            self._paciente = get_object_or_404(Paciente, pk=self.kwargs["pk"])
        return self._paciente


class EsCuidadorDelPacienteMixin(UserPassesTestMixin):
    """Any active cuidador, or the patient themself -- read access to
    the printable report. Denies anonymous users (handled together with
    `LoginRequiredMixin`)."""

    def test_func(self):
        if not self.request.user.is_authenticated:
            return False
        paciente = self.get_paciente()
        user = self.request.user
        return es_cuidador(user, paciente) or paciente.usuario_id == user.id


class InformeView(
    LoginRequiredMixin, PacienteEnPkMixin, EsCuidadorDelPacienteMixin, TemplateView
):
    """GET /pacientes/<id>/informe/

    Printable report for `paciente`: name, the last-30-days adherence
    percentage (`services.adherencia_ultimo_mes`), and non-deleted
    notes written in the last 30 days.
    """

    template_name = "panel/informe.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        paciente = self.get_paciente()
        desde = timezone.now() - timedelta(days=30)
        context["paciente"] = paciente
        context["adherencia_mensual"] = services.adherencia_ultimo_mes(paciente)
        context["notas"] = Nota.objects.filter(
            paciente=paciente, eliminada=False, creado_en__gte=desde
        ).order_by("-creado_en")
        return context


class PanelAppView(
    LoginRequiredMixin, PacienteEnPkMixin, EsCuidadorDelPacienteMixin, TemplateView
):
    """GET /pacientes/<id>/panel/

    Mounts the React "panel del dia" bundle (Task 19/20) -- a thin HTML
    shell loading the Vite build's hashed JS/CSS entrypoints
    (`get_vite_assets`). The bundle itself fetches data client-side from
    `GET /api/pacientes/<id>/panel/` (`views_api.PanelDiaView`), so this
    view's own job is just resolving `paciente` for the permission check
    and passing the current entrypoint filenames to the template. Access
    matches `InformeView`'s: any active cuidador, or the patient
    themself.
    """

    template_name = "panel/index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        paciente = self.get_paciente()
        context["paciente"] = paciente
        context["vite"] = get_vite_assets()
        return context
