"""Vistas con plantilla (server-rendered) de la app pacientes.

Son una capa SEPARADA y paralela a `views_api.py` (la API de DRF): los
"formularios validados" que pide la guía del máster, independientes del
panel de React. Hacen las mismas operaciones de modelo que las vistas de
la API y reutilizan las MISMAS funciones de permisos de `permissions.py`
(`es_principal`) -- nunca se reimplementa la lógica de roles aquí.

Cada vista que modifica algo llama a `registrar_auditoria` ella misma,
justo después del cambio, en el mismo método -- igual que hace
`views_api.py` -- para que el rastro de auditoría sea fácil de localizar.
"""
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import FormView, ListView, TemplateView, View

from apps.pacientes.forms import AutonomiaForm, CuidadorInviteForm, PacienteCreateForm
from apps.pacientes.models import LogAuditoria, Paciente, RelacionCuidado
from apps.pacientes.permissions import (
    RevocarUltimoPrincipalError,
    es_principal,
    registrar_auditoria,
    revocar_relacion,
)

User = get_user_model()


class MisPacientesView(LoginRequiredMixin, TemplateView):
    """GET /pacientes/ -- "Mis pacientes": la página a la que se llega
    tras iniciar sesión (`settings.LOGIN_REDIRECT_URL`).

    Lista cada `Paciente` sobre el que el usuario tiene una
    `RelacionCuidado` activa (como principal o secundario), más su
    propia ficha de `Paciente` si quien ha entrado es el propio paciente.
    Cada fila enlaza a las `listas` de ese paciente (medicación/notas/
    citas), al `informe` y al `panel` de React, y -- solo si es
    principal -- también a gestión de cuidadores/autonomía/auditoría.
    "Crear paciente" sigue siendo un enlace más desde aquí, no el destino
    forzoso al entrar (eso fue justo lo que arregló la revisión final:
    antes de esto no había ninguna página desde la que navegar la app).
    """

    template_name = "pacientes/mis_pacientes.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        pacientes_como_cuidador = list(
            Paciente.objects.filter(
                relaciones_cuidado__cuidador=user, relaciones_cuidado__activo=True
            )
            .distinct()
            .order_by("nombre")
        )
        ids_vistos = {paciente.id for paciente in pacientes_como_cuidador}

        filas = [
            {"paciente": paciente, "es_principal": es_principal(user, paciente)}
            for paciente in pacientes_como_cuidador
        ]

        # La cuenta del propio paciente también tiene su ficha de
        # `Paciente` (ver el docstring de `PacienteCreateView`: siempre
        # es un `User` nuevo y distinto, nunca reutilizado como
        # cuidador), así que normalmente no estará ya en
        # `pacientes_como_cuidador` -- pero se comprueba con
        # `ids_vistos` por si acaso, para no duplicar la fila.
        paciente_propio = getattr(user, "paciente", None)
        if paciente_propio is not None and paciente_propio.id not in ids_vistos:
            filas.append({"paciente": paciente_propio, "es_principal": False})

        context["filas"] = filas
        return context


class PacienteEsPrincipalMixin(UserPassesTestMixin):
    """Restringe una vista al cuidador principal activo del `Paciente`
    que indique el `pk` de la URL.

    Reutiliza `permissions.es_principal` -- la misma función que envuelve
    `api_permissions.EsCuidadorPrincipal` para la API -- así la lógica de
    roles está definida una sola vez. Un usuario anónimo se redirige al
    login (302, comportamiento por defecto de `UserPassesTestMixin`); un
    usuario autenticado que no sea el principal recibe un 403, igual que
    en la API.
    """

    def get_paciente(self):
        if not hasattr(self, "_paciente"):
            self._paciente = get_object_or_404(Paciente, pk=self.kwargs["pk"])
        return self._paciente

    def test_func(self):
        if not self.request.user.is_authenticated:
            return False
        return es_principal(self.request.user, self.get_paciente())


class PacienteCreateView(LoginRequiredMixin, FormView):
    """Da de alta a un paciente nuevo.

    Es el equivalente en plantilla de `views_api.PacienteCreateView`:
    cualquier usuario autenticado puede hacerlo, y siempre crea un `User`
    nuevo para el paciente (nunca `request.user`), quedando quien hace la
    petición como su cuidador principal.
    """

    template_name = "pacientes/paciente_form.html"
    form_class = PacienteCreateForm

    def form_valid(self, form):
        data = form.cleaned_data
        paciente_usuario = User.objects.create_user(
            username=data["username"], password=data["password"]
        )
        paciente = Paciente.objects.create(
            usuario=paciente_usuario,
            nombre=data["nombre"],
            fecha_nacimiento=data["fecha_nacimiento"],
            condiciones_cronicas=data["condiciones_cronicas"],
            puede_autogestionarse=data["puede_autogestionarse"],
        )
        RelacionCuidado.objects.create(
            cuidador=self.request.user,
            paciente=paciente,
            rol=RelacionCuidado.Rol.PRINCIPAL,
            activo=True,
        )
        messages.success(self.request, f"Paciente {paciente.nombre} creado.")
        return redirect(reverse("pacientes:auditoria", args=[paciente.pk]))


class CuidadorInviteView(LoginRequiredMixin, PacienteEsPrincipalMixin, FormView):
    """Invita a un cuidador secundario para un paciente. Solo el
    principal -- equivalente en plantilla de
    `views_api.PacienteCuidadoresView`."""

    template_name = "pacientes/cuidador_form.html"
    form_class = CuidadorInviteForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["paciente"] = self.get_paciente()
        return context

    def form_valid(self, form):
        paciente = self.get_paciente()
        data = form.cleaned_data
        nuevo_cuidador = User.objects.create_user(
            username=data["username"], password=data["password"]
        )
        RelacionCuidado.objects.create(
            cuidador=nuevo_cuidador,
            paciente=paciente,
            rol=RelacionCuidado.Rol.SECUNDARIO,
            activo=True,
        )
        registrar_auditoria(
            actor=self.request.user,
            paciente=paciente,
            accion=LogAuditoria.Accion.INVITAR_CUIDADOR,
            detalle=f"Invitado: {nuevo_cuidador.username}",
        )
        messages.success(self.request, f"Cuidador {nuevo_cuidador.username} invitado.")
        return redirect(reverse("pacientes:auditoria", args=[paciente.pk]))


class AutonomiaUpdateView(LoginRequiredMixin, PacienteEsPrincipalMixin, FormView):
    """Cambia `Paciente.puede_autogestionarse`. Solo el principal --
    equivalente en plantilla de `views_api.PacienteAutonomiaView`."""

    template_name = "pacientes/autonomia.html"
    form_class = AutonomiaForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["paciente"] = self.get_paciente()
        return context

    def get_initial(self):
        initial = super().get_initial()
        initial["puede_autogestionarse"] = self.get_paciente().puede_autogestionarse
        return initial

    def form_valid(self, form):
        paciente = self.get_paciente()
        valor_anterior = paciente.puede_autogestionarse
        valor_nuevo = form.cleaned_data["puede_autogestionarse"]
        paciente.puede_autogestionarse = valor_nuevo
        paciente.save(update_fields=["puede_autogestionarse"])
        registrar_auditoria(
            actor=self.request.user,
            paciente=paciente,
            accion=LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
            detalle=f"{valor_anterior} -> {valor_nuevo}",
        )
        messages.success(self.request, "Autonomía actualizada.")
        return redirect(reverse("pacientes:cuidadores", args=[paciente.pk]))


class AuditoriaListView(LoginRequiredMixin, PacienteEsPrincipalMixin, ListView):
    """Historial de auditoría de un paciente, solo lectura. Solo el
    principal -- equivalente en plantilla de
    `views_api.PacienteAuditoriaView`. Al ser un `ListView`, solo define
    `get`, así que un POST/PUT/DELETE aquí se rechaza con 405."""

    template_name = "pacientes/auditoria.html"
    context_object_name = "logs"

    def get_queryset(self):
        return (
            LogAuditoria.objects.filter(paciente=self.get_paciente())
            .select_related("actor")
            .order_by("-creado_en", "-id")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["paciente"] = self.get_paciente()
        return context


class CuidadoresListView(LoginRequiredMixin, PacienteEsPrincipalMixin, ListView):
    """Lista los cuidadores activos de un paciente (principal y
    secundarios), fusionada con la gestión de autonomía en una sola
    pantalla "Cuidadores y permisos". Solo el principal.

    Las acciones que se ofrecen desde aquí son: ascender un secundario a
    principal (`CuidadorAscenderView`), revocar a un cuidador SECUNDARIO
    (`CuidadorRevocarView`) y cambiar la autonomía del paciente (el
    formulario de aquí apunta a `AutonomiaUpdateView`, que sigue siendo
    la vista que procesa el `POST`).
    """

    template_name = "pacientes/cuidadores_permisos.html"
    context_object_name = "relaciones"

    def get_queryset(self):
        return (
            RelacionCuidado.objects.filter(paciente=self.get_paciente(), activo=True)
            .select_related("cuidador")
            .order_by("rol", "cuidador__username")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["paciente"] = self.get_paciente()
        context["autonomia_form"] = AutonomiaForm(
            initial={"puede_autogestionarse": self.get_paciente().puede_autogestionarse}
        )
        return context


class RelacionEsPrincipalMixin(UserPassesTestMixin):
    """Restringe una vista al cuidador principal activo del `Paciente`
    ligado a la `RelacionCuidado` que indique el `pk` de la URL (no un
    `pk` de `Paciente` directamente) -- la versión de
    `PacienteEsPrincipalMixin` para una acción identificada por la
    propia relación (el mismo reparto que usa `apps.seguimiento.views`
    entre `PacienteEnPkMixin` y `CitaObjetoMixin`/`MedicacionObjetoMixin`).
    """

    def get_relacion(self):
        if not hasattr(self, "_relacion"):
            self._relacion = get_object_or_404(RelacionCuidado, pk=self.kwargs["pk"])
        return self._relacion

    def test_func(self):
        if not self.request.user.is_authenticated:
            return False
        return es_principal(self.request.user, self.get_relacion().paciente)


class CuidadorRevocarView(LoginRequiredMixin, RelacionEsPrincipalMixin, View):
    """Solo POST: revoca la `RelacionCuidado` de un cuidador. Solo el
    principal, resuelto a partir del propio paciente de la relación
    (nunca de otra parte de la URL) -- equivalente en plantilla de
    `views_api.RelacionRevocarView`.

    Reutiliza `permissions.revocar_relacion` para la comprobación de
    "no te quedes sin principal" -- revocar al último principal activo
    se rechaza con un mensaje de error en vez de aplicarse, usando
    exactamente la misma función que llama la API, nunca una copia. La
    plantilla (`cuidadores_list.html`) solo muestra el botón "Revocar"
    en una fila SECUNDARIO, así que ese bloqueo no debería saltar nunca
    desde aquí en la práctica -- pero se mantiene en la función
    compartida igualmente, porque el permiso de esta vista no evita por
    sí solo que alguien mande a mano un POST con el id de una relación
    principal.
    """

    def post(self, request, *args, **kwargs):
        relacion = self.get_relacion()
        paciente = relacion.paciente
        try:
            revocar_relacion(relacion)
        except RevocarUltimoPrincipalError as exc:
            messages.error(request, str(exc))
            return redirect(reverse("pacientes:cuidadores", args=[paciente.pk]))

        registrar_auditoria(
            actor=request.user,
            paciente=paciente,
            accion=LogAuditoria.Accion.RETIRAR_CUIDADOR,
            detalle=f"Revocado: {relacion.cuidador.username}",
        )
        messages.success(request, f"Acceso de {relacion.cuidador.username} revocado.")
        return redirect(reverse("pacientes:cuidadores", args=[paciente.pk]))


class CuidadorAscenderView(LoginRequiredMixin, RelacionEsPrincipalMixin, View):
    """POST /pacientes/relaciones/<id>/ascender/ -- solo el principal.

    Asciende un cuidador secundario a principal. No hay límite de
    principales simultáneos por paciente (decisión de diseño original),
    así que esto solo añade una forma de llegar a ese estado desde la
    interfaz, antes solo alcanzable editando el admin de Django a mano.
    """

    def post(self, request, *args, **kwargs):
        relacion = self.get_relacion()
        relacion.rol = RelacionCuidado.Rol.PRINCIPAL
        relacion.save(update_fields=["rol"])
        registrar_auditoria(
            actor=request.user,
            paciente=relacion.paciente,
            accion=LogAuditoria.Accion.ASCENDER_CUIDADOR,
            detalle=f"Ascendido: {relacion.cuidador.username}",
        )
        messages.success(request, f"{relacion.cuidador.username} ahora es cuidador principal.")
        return redirect(reverse("pacientes:cuidadores", args=[relacion.paciente.pk]))


class PacienteArchivarToggleView(LoginRequiredMixin, PacienteEsPrincipalMixin, View):
    """GET/POST /pacientes/<id>/archivar/ -- solo el principal.

    Pantalla de confirmación antes de archivar o reactivar un paciente
    (`Paciente.activo`): no es un botón de un solo clic, porque archivar
    tiene consecuencias (el paciente deja de salir como activo, aunque su
    historial se conserva intacto). El mismo botón sirve para reactivar,
    según el estado actual.
    """

    template_name = "pacientes/paciente_archivar_confirm.html"

    def get(self, request, *args, **kwargs):
        paciente = self.get_paciente()
        return render(request, self.template_name, {"paciente": paciente})

    def post(self, request, *args, **kwargs):
        paciente = self.get_paciente()
        paciente.activo = not paciente.activo
        paciente.save(update_fields=["activo"])
        registrar_auditoria(
            actor=request.user,
            paciente=paciente,
            accion=LogAuditoria.Accion.ARCHIVAR_PACIENTE,
            detalle=f"activo -> {paciente.activo}",
        )
        mensaje = "reactivado" if paciente.activo else "archivado"
        messages.success(request, f"Paciente {mensaje}.")
        return redirect(reverse("pacientes:mis-pacientes"))
