"""Vistas renderizadas por el servidor (con templates) de la app panel:
el "informe exportable" imprimible (Task 18).

Esta es una superficie SEPARADA y paralela a la `PanelDiaView` de DRF
en `views_api.py` -- la misma separación que hay entre
`apps.seguimiento.views` y su `views_api.py`. Es, a propósito, una
plantilla de Django normal con una hoja de estilos `@media print`, no
un PDF generado en el servidor: este proyecto evita a propósito
dependencias nativas al estilo WeasyPrint/reportlab/xhtml2pdf, por
fiabilidad en el despliegue. "Exportar" el informe significa usar el
Imprimir / Guardar como PDF del propio navegador en esta página.

Los mixins de permisos usados abajo (`PacienteEnPkMixin`,
`EsCuidadorDelPacienteMixin`) viven en `apps.pacientes.mixins` -- son
el mismo mixin que usa `apps.seguimiento.views`, no una copia local, y
por debajo siguen delegando siempre en `apps.pacientes.permissions`.
El acceso aquí coincide con la regla de `EsCuidadorDelPacienteMixin`:
cualquier cuidador activo, o el propio paciente, ya que esto es acceso
de solo lectura, puramente informativo, no una acción de escritura.
"""
from datetime import date, timedelta

from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils import timezone
from django.views.generic import TemplateView

from apps.pacientes.mixins import EsCuidadorDelPacienteMixin, PacienteEnPkMixin
from apps.pacientes.permissions import es_principal, paciente_activo, puede_registrar
from apps.panel.vite_assets import get_vite_assets
from apps.seguimiento import services
from apps.seguimiento.forms import NotaForm
from apps.seguimiento.models import Nota


class InformeView(
    LoginRequiredMixin, PacienteEnPkMixin, EsCuidadorDelPacienteMixin, TemplateView
):
    """GET /pacientes/<id>/informe/

    Informe imprimible de `paciente`: nombre, el porcentaje de
    adherencia de los últimos 30 días (`services.adherencia_ultimo_mes`)
    y las notas no eliminadas escritas en esos últimos 30 días.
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

    Monta el bundle de React del "panel del día" (Task 19/20) -- un
    HTML mínimo que carga los puntos de entrada JS/CSS con hash que
    genera el build de Vite (`get_vite_assets`). El propio bundle pide
    los datos desde el cliente a `GET /api/pacientes/<id>/panel/`
    (`views_api.PanelDiaView`), así que el único trabajo de esta vista
    es resolver `paciente` para la comprobación de permisos y pasarle a
    la plantilla los nombres de archivo actuales de esos entrypoints.
    El acceso es el mismo que el de `InformeView`: cualquier cuidador
    activo, o el propio paciente.
    """

    template_name = "panel/index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        paciente = self.get_paciente()
        hoy = date.today()
        nacimiento = paciente.fecha_nacimiento
        edad = hoy.year - nacimiento.year - ((hoy.month, hoy.day) < (nacimiento.month, nacimiento.day))
        context["paciente"] = paciente
        context["vite"] = get_vite_assets()
        context["edad"] = edad
        context["rol_actual"] = (
            "Paciente" if paciente.usuario_id == self.request.user.id
            else "Cuidador principal" if es_principal(self.request.user, paciente)
            else "Cuidador secundario"
        )
        # No basta con `puede_registrar`: un paciente archivado bloquea
        # la creación de notas nuevas (`RequierePacienteActivoMixin` en
        # `NotaCreateView`), así que el formulario tampoco debe
        # aparecer aquí -- si no, el principal lo rellena y se
        # encuentra con un 403 al enviarlo.
        context["puede_anotar"] = puede_registrar(
            self.request.user, paciente
        ) and paciente_activo(paciente)
        context["nota_form"] = NotaForm()
        return context
