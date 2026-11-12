# Panel-como-hub, navegación clara y funciones nuevas — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Convertir el Panel de cada paciente en el hub real de navegación, arreglar
los enlaces de vuelta que faltan, unificar nombres inconsistentes entre menú y
título, y añadir 7 funciones pedidas desde la perspectiva de un cuidador real
(archivar paciente, nota rápida, varias citas próximas, tendencia de adherencia,
deshacer una toma, filtro de notas por fecha, ascender cuidador), más un pase de
modernización visual.

**Architecture:** Sin cambios de arquitectura: Django 5.2 + DRF + sesión/CSRF se
mantienen intactos; el panel de React (`frontend/src/Panel.jsx`) crece en datos
que ya expone la API, nunca en rutas propias ni en lógica de permisos nueva. Todo
el trabajo de navegación es renderizado por Django (plantillas e includes).

**Tech Stack:** Django 5.2, DRF, pytest, React 18 + Vite, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-11-panel-hub-navegacion-design.md`

## Global Constraints

- Ningún `name=` de URL existente cambia (`pacientes:cuidadores`, `pacientes:autonomia`, `pacientes:auditoria`, `seguimiento:listas`, `panel:informe`, `panel:panel-app` se mantienen literalmente).
- No se introduce Celery, notificaciones push/email, ni PDF generado en servidor.
- El panel de React sigue siendo la única vista en React, sin router ni rutas propias nuevas (ver spec §2, "fuera de alcance").
- Todo permiso nuevo reutiliza una función ya existente de `apps.pacientes.permissions` (nunca una comprobación nueva hecha a mano) — ver spec §6.
- `on_delete=PROTECT` para cualquier FK nueva que guarde autoría (no se introduce ninguna en este plan).
- Comentarios y docstrings en español, tono coloquial-profesional, como el resto del código ya traducido.
- La suite completa (262 tests de backend + 9 de frontend a día de hoy) tiene que seguir en verde después de cada tarea — ninguna tarea se da por cerrada con un test roto.

## Review Focus

- Ascender un `RelacionCuidado` que pertenece a OTRO paciente del que quien actúa no es principal: debe dar 403/404, nunca ascender una relación ajena por un id adivinado.
- Un cuidador secundario visitando directamente "Cuidadores y permisos" tras la fusión de vistas sigue recibiendo 403 — el merge de contexto no debe aflojar sin querer el permiso ya existente.
- La nota rápida del hub no se muestra ni se acepta si `puede_registrar` es `False` para quien mira (paciente no autónomo) — el formulario no debe aparecer aunque el servidor ya lo rechazaría.
- Deshacer una toma registrada AYER (aunque sea técnicamente "la última tuya" si no has registrado ninguna hoy) debe rechazarse — el corte es por fecha exacta, no por "la más reciente en la base de datos".
- Un filtro de notas con `desde` posterior a `hasta`, o con una fecha mal formada en la querystring, no debe romper la vista con un 500 — se ignora el filtro o se devuelve una lista vacía con normalidad.

---

## Task 1: Nuevo valor de auditoría `ASCENDER_CUIDADOR`

**Files:**
- Modify: `backend/apps/pacientes/models.py:81-85` (`LogAuditoria.Accion`)
- Create: `backend/apps/pacientes/migrations/0003_logauditoria_ascender_cuidador.py` (o el siguiente número libre)
- Test: `backend/apps/pacientes/tests/test_models.py`

**Interfaces:**
- Produces: `LogAuditoria.Accion.ASCENDER_CUIDADOR` (valor `"ascender_cuidador"`, etiqueta `"Ascender cuidador"`), usado por la Tarea 5.

- [ ] **Step 1: Escribe el test que falla**

```python
def test_ascender_cuidador_es_una_accion_valida():
    assert LogAuditoria.Accion.ASCENDER_CUIDADOR == "ascender_cuidador"
```

- [ ] **Step 2: Corre el test y comprueba que falla**

Run: `pytest apps/pacientes/tests/test_models.py::test_ascender_cuidador_es_una_accion_valida -v`
Expected: FAIL (`AttributeError`)

- [ ] **Step 3: Añade el choice y genera la migración**

En `LogAuditoria.Accion`, añade `ASCENDER_CUIDADOR = "ascender_cuidador", "Ascender cuidador"` junto a los 4 valores ya existentes. Corre `python manage.py makemigrations pacientes`.

- [ ] **Step 4: Corre el test y comprueba que pasa**

Run: `pytest apps/pacientes/tests/test_models.py::test_ascender_cuidador_es_una_accion_valida -v`
Expected: PASS

- [ ] **Step 5: Corre toda la suite de pacientes y commitea**

Run: `pytest apps/pacientes -q`

```bash
git add apps/pacientes/models.py apps/pacientes/migrations/ apps/pacientes/tests/test_models.py
git commit -m "feat: add ASCENDER_CUIDADOR audit action"
```

---

## Task 2: Include compartido "Volver al panel"

**Files:**
- Create: `backend/apps/pacientes/templates/pacientes/_volver_panel.html`
- Modify: `backend/apps/pacientes/templates/pacientes/auditoria.html:5-6`
- Modify: `backend/apps/panel/templates/panel/informe.html:21-22`
- Test: `backend/apps/pacientes/tests/test_views.py`, `backend/apps/panel/tests/test_informe.py`

**Interfaces:**
- Produces: `{% include "pacientes/_volver_panel.html" %}` — pinta `<a class="pill" href="{% url 'panel:panel-app' paciente.pk %}">← Volver al panel de {{ paciente.nombre }}</a>`, apoyándose en que `paciente` ya está en el contexto de toda plantilla que lo use (no hace falta pasarlo explícitamente con `with`). Lo usan también, directamente al crearlas, las Tareas 3 (confirmación de archivar) y 4 (Cuidadores y permisos).

Las plantillas `medicacion_form.html`, `cita_form.html` y `nota_form.html` **no se tocan**: ya tienen su propio "Volver al seguimiento" y añadir un segundo enlace ahí sería ruido, no claridad.

- [ ] **Step 1: Escribe los tests que fallan**

```python
def test_historial_tiene_enlace_de_vuelta_al_panel(client, principal_logueado, paciente_activo):
    resp = client.get(reverse("pacientes:auditoria", args=[paciente_activo.pk]))
    assert reverse("panel:panel-app", args=[paciente_activo.pk]).encode() in resp.content

def test_informe_tiene_enlace_de_vuelta_al_panel(client, principal_logueado, paciente_activo):
    resp = client.get(reverse("panel:informe", args=[paciente_activo.pk]))
    assert reverse("panel:panel-app", args=[paciente_activo.pk]).encode() in resp.content
```

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `pytest apps/pacientes/tests/test_views.py -k vuelve_al_panel apps/panel/tests/test_informe.py -k vuelve_al_panel -v`
Expected: FAIL

- [ ] **Step 3: Crea el include y úsalo en las dos plantillas existentes**

`_volver_panel.html`:
```html
<p><a class="pill" href="{% url 'panel:panel-app' paciente.pk %}">&larr; Volver al panel de {{ paciente.nombre }}</a></p>
```

En `auditoria.html`, justo debajo de `{% block content %}` y antes del `<h1>` (línea 6), añade `{% include "pacientes/_volver_panel.html" %}`. Lo mismo en `informe.html`, debajo de `{% block content %}` (línea 22), antes de su `<h1>`.

- [ ] **Step 4: Corre los tests y comprueba que pasan**

Run: `pytest apps/pacientes/tests/test_views.py apps/panel/tests/test_informe.py -v`
Expected: PASS

- [ ] **Step 5: Commitea**

```bash
git add apps/pacientes/templates/pacientes/_volver_panel.html apps/pacientes/templates/pacientes/auditoria.html apps/panel/templates/panel/informe.html apps/pacientes/tests/test_views.py apps/panel/tests/test_informe.py
git commit -m "feat: add a shared back-to-panel link for per-patient screens"
```

---

## Task 3: Archivar / reactivar paciente (vista de plantilla nueva)

**Files:**
- Modify: `backend/apps/pacientes/views.py` (añadir al final)
- Modify: `backend/apps/pacientes/urls.py:13-29`
- Create: `backend/apps/pacientes/templates/pacientes/paciente_archivar_confirm.html`
- Test: `backend/apps/pacientes/tests/test_views.py`

**Interfaces:**
- Consumes: `permissions.es_principal`, `permissions.registrar_auditoria`, `LogAuditoria.Accion.ARCHIVAR_PACIENTE` (ya existen); el include de la Tarea 2.
- Produces: URL `pacientes:paciente-archivar` (`GET`/`POST` en `<int:pk>/archivar/`), usada por la Tarea 7 (fila de navegación del hub).

- [ ] **Step 1: Escribe los tests que fallan**

```python
def test_principal_puede_ver_confirmacion_de_archivar(client, principal_logueado, paciente_activo):
    resp = client.get(reverse("pacientes:paciente-archivar", args=[paciente_activo.pk]))
    assert resp.status_code == 200

def test_secundario_no_puede_archivar(client, secundario_logueado, paciente_activo):
    resp = client.post(reverse("pacientes:paciente-archivar", args=[paciente_activo.pk]))
    assert resp.status_code == 403

def test_post_archiva_y_registra_auditoria(client, principal_logueado, paciente_activo):
    resp = client.post(reverse("pacientes:paciente-archivar", args=[paciente_activo.pk]))
    paciente_activo.refresh_from_db()
    assert resp.status_code == 302
    assert paciente_activo.activo is False
    assert LogAuditoria.objects.filter(
        paciente=paciente_activo, accion=LogAuditoria.Accion.ARCHIVAR_PACIENTE
    ).exists()

def test_post_reactiva_un_paciente_archivado(client, principal_logueado, paciente_archivado):
    resp = client.post(reverse("pacientes:paciente-archivar", args=[paciente_archivado.pk]))
    paciente_archivado.refresh_from_db()
    assert resp.status_code == 302
    assert paciente_archivado.activo is True
```

(Usa las fixtures/factories que ya existen en `tests/conftest.py`/`tests/factories.py`; añade `paciente_archivado` a `factories.py` si no existe ya una variante con `activo=False`.)

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `pytest apps/pacientes/tests/test_views.py -k archivar -v`
Expected: FAIL (`NoReverseMatch` o 404)

- [ ] **Step 3: Implementa `PacienteArchivarToggleView` en `views.py`**

`class PacienteArchivarToggleView(LoginRequiredMixin, PacienteEsPrincipalMixin, View)`, con `template_name = "pacientes/paciente_archivar_confirm.html"`.
- `get`: renderiza la plantilla de confirmación con `paciente` en el contexto (muestra "¿Archivar?" si `paciente.activo`, "¿Reactivar?" si no).
- `post`: `paciente.activo = not paciente.activo; paciente.save(update_fields=["activo"])`; registra auditoría con `LogAuditoria.Accion.ARCHIVAR_PACIENTE` y `detalle=f"activo -> {paciente.activo}"`; mensaje de éxito acorde; redirige a `pacientes:mis-pacientes`.

En `urls.py`, añade `path("<int:pk>/archivar/", views.PacienteArchivarToggleView.as_view(), name="paciente-archivar")`.

La plantilla `paciente_archivar_confirm.html` extiende `pacientes/base.html`, incluye `{% include "pacientes/_volver_panel.html" %}` arriba (es el "cancelar"; no hace falta otro enlace de cancelar aparte), pregunta de confirmación clara ("¿Seguro que quieres archivar a {{ paciente.nombre }}? Podrás reactivarlo cuando quieras." / el texto inverso si ya está archivado) y un botón de confirmar (`class="btn"` si reactiva, `class="pill pill-danger"` si archiva) dentro de un `<form method="post">`.

- [ ] **Step 4: Corre los tests y comprueba que pasan**

Run: `pytest apps/pacientes/tests/test_views.py -k archivar -v`
Expected: PASS

- [ ] **Step 5: Commitea**

```bash
git add apps/pacientes/views.py apps/pacientes/urls.py apps/pacientes/templates/pacientes/paciente_archivar_confirm.html apps/pacientes/tests/
git commit -m "feat: add archive/reactivate patient screen"
```

---

## Task 4: Fusión "Cuidadores y permisos" (Cuidadores + Autonomía)

**Files:**
- Modify: `backend/apps/pacientes/views.py` (`CuidadoresListView`, `AutonomiaUpdateView`)
- Create: `backend/apps/pacientes/templates/pacientes/cuidadores_permisos.html`
- Delete: `backend/apps/pacientes/templates/pacientes/cuidadores_list.html`
- Modify: `backend/apps/pacientes/templates/pacientes/cuidador_form.html:13-16`
- Modify: `backend/apps/pacientes/templates/pacientes/auditoria.html` (pill-group final)
- Test: `backend/apps/pacientes/tests/test_views.py`

**Interfaces:**
- Produces: `CuidadoresListView` ahora expone en su contexto, además de `relaciones` y `paciente`: `autonomia_form` (una `AutonomiaForm` con `initial={"puede_autogestionarse": paciente.puede_autogestionarse}`).
- No cambia ninguna URL ni el nombre de ninguna vista.

- [ ] **Step 1: Escribe los tests que fallan**

```python
def test_cuidadores_incluye_formulario_de_autonomia(client, principal_logueado, paciente_activo):
    resp = client.get(reverse("pacientes:cuidadores", args=[paciente_activo.pk]))
    assert resp.status_code == 200
    assert "autonomia_form" in resp.context

def test_secundario_no_accede_a_cuidadores_y_permisos(client, secundario_logueado, paciente_activo):
    resp = client.get(reverse("pacientes:cuidadores", args=[paciente_activo.pk]))
    assert resp.status_code == 403

def test_guardar_autonomia_redirige_a_cuidadores(client, principal_logueado, paciente_activo):
    resp = client.post(
        reverse("pacientes:autonomia", args=[paciente_activo.pk]),
        {"puede_autogestionarse": True},
    )
    assert resp.status_code == 302
    assert resp.url == reverse("pacientes:cuidadores", args=[paciente_activo.pk])
```

Busca y actualiza también cualquier test ya existente que afirme que `AutonomiaUpdateView.form_valid` redirige a `pacientes:autonomia` (en `test_views.py`) — ese comportamiento cambia a propósito en esta tarea.

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `pytest apps/pacientes/tests/test_views.py -k "cuidadores or autonomia" -v`
Expected: FAIL

- [ ] **Step 3: Implementa el merge**

En `CuidadoresListView.get_context_data`, añade:
```python
from apps.pacientes.forms import AutonomiaForm
context["autonomia_form"] = AutonomiaForm(
    initial={"puede_autogestionarse": self.get_paciente().puede_autogestionarse}
)
```
y cambia `template_name` a `"pacientes/cuidadores_permisos.html"`.

En `AutonomiaUpdateView.form_valid`, cambia la redirección final de
`reverse("pacientes:autonomia", args=[paciente.pk])` a
`reverse("pacientes:cuidadores", args=[paciente.pk])`.

Crea `cuidadores_permisos.html`: `{% include "pacientes/_volver_panel.html" %}` arriba, el `<h1>Cuidadores y permisos de {{ paciente.nombre }}</h1>`, la tabla de cuidadores ya existente (copiada de `cuidadores_list.html`), y debajo un segundo bloque `<h2>Autonomía</h2>` con `<form method="post" action="{% url 'pacientes:autonomia' paciente.pk %}">{% csrf_token %}{{ autonomia_form.as_p }}<button type="submit">Guardar</button></form>`. Conserva el `pill-group` final con "Invitar cuidador" y "Ver auditoría". Borra `cuidadores_list.html`.

En `cuidador_form.html`, cambia el pill "Gestionar autonomía" por `<a class="pill" href="{% url 'pacientes:cuidadores' paciente.pk %}">Cuidadores y permisos</a>`.

En `auditoria.html`, fusiona los dos pills "Gestionar cuidadores" y "Gestionar autonomía" en uno solo: `<a class="pill" href="{% url 'pacientes:cuidadores' paciente.pk %}">Cuidadores y permisos</a>`.

- [ ] **Step 4: Corre los tests y comprueba que pasan**

Run: `pytest apps/pacientes/tests/test_views.py -v`
Expected: PASS (toda la suite de la app, no solo los nuevos — por el cambio de redirección)

- [ ] **Step 5: Commitea**

```bash
git add apps/pacientes/views.py apps/pacientes/templates/pacientes/ apps/pacientes/tests/test_views.py
git commit -m "feat: merge Cuidadores and Autonomia into one screen"
```

---

## Task 5: Ascender cuidador a principal

**Files:**
- Modify: `backend/apps/pacientes/views.py` (añadir al final)
- Modify: `backend/apps/pacientes/urls.py`
- Modify: `backend/apps/pacientes/templates/pacientes/cuidadores_permisos.html` (de la Tarea 4)
- Test: `backend/apps/pacientes/tests/test_views.py`

**Interfaces:**
- Consumes: `RelacionEsPrincipalMixin` (ya existe en `views.py`, misma clase que usa `CuidadorRevocarView`); `LogAuditoria.Accion.ASCENDER_CUIDADOR` (Tarea 1).
- Produces: URL `pacientes:relacion-ascender` (`POST` en `relaciones/<int:pk>/ascender/`).

- [ ] **Step 1: Escribe los tests que fallan**

```python
def test_principal_puede_ascender_a_secundario(client, principal_logueado, relacion_secundaria):
    resp = client.post(reverse("pacientes:relacion-ascender", args=[relacion_secundaria.pk]))
    relacion_secundaria.refresh_from_db()
    assert resp.status_code == 302
    assert relacion_secundaria.rol == RelacionCuidado.Rol.PRINCIPAL
    assert LogAuditoria.objects.filter(
        paciente=relacion_secundaria.paciente,
        accion=LogAuditoria.Accion.ASCENDER_CUIDADOR,
    ).exists()

def test_secundario_no_puede_ascender_a_nadie(client, secundario_logueado, relacion_secundaria):
    resp = client.post(reverse("pacientes:relacion-ascender", args=[relacion_secundaria.pk]))
    assert resp.status_code == 403

def test_no_se_puede_ascender_una_relacion_de_otro_paciente(client, principal_logueado, relacion_de_otro_paciente):
    resp = client.post(reverse("pacientes:relacion-ascender", args=[relacion_de_otro_paciente.pk]))
    assert resp.status_code == 403
```

(`relacion_de_otro_paciente`: una `RelacionCuidado` cuyo paciente NO es el que gestiona `principal_logueado` — confirma que `RelacionEsPrincipalMixin.test_func` resuelve el paciente a través de la propia relación, nunca de otra parte de la URL. Añádela a `factories.py` si hace falta. Esta prueba es, literalmente, la del primer punto de "Review Focus".)

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `pytest apps/pacientes/tests/test_views.py -k ascender -v`
Expected: FAIL

- [ ] **Step 3: Implementa `CuidadorAscenderView`**

```python
class CuidadorAscenderView(LoginRequiredMixin, RelacionEsPrincipalMixin, View):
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
```

En `urls.py`: `path("relaciones/<int:pk>/ascender/", views.CuidadorAscenderView.as_view(), name="relacion-ascender")`.

En `cuidadores_permisos.html`, dentro de la fila de cada SECUNDARIO (junto al botón "Revocar"), añade:
```html
<form action="{% url 'pacientes:relacion-ascender' relacion.pk %}" method="post" style="display:inline">
    {% csrf_token %}
    <button type="submit" class="pill">Ascender a principal</button>
</form>
```

- [ ] **Step 4: Corre los tests y comprueba que pasan**

Run: `pytest apps/pacientes/tests/test_views.py -k ascender -v`
Expected: PASS

- [ ] **Step 5: Commitea**

```bash
git add apps/pacientes/views.py apps/pacientes/urls.py apps/pacientes/templates/pacientes/cuidadores_permisos.html apps/pacientes/tests/test_views.py
git commit -m "feat: let the principal promote a secondary caregiver"
```

---

## Task 6: Cuatro iconos nuevos

**Files:**
- Modify: `backend/apps/pacientes/templatetags/icons.py:14-28` (diccionario `_PATHS`)
- Test: ninguno dedicado — se cubre indirectamente al usarlos en la Tarea 7 (si `icon` recibe un nombre que no está en `_PATHS`, ya devuelve `""` sin error, comportamiento ya cubierto).

**Interfaces:**
- Produces: `{% icon "calendar" %}`, `{% icon "users" %}`, `{% icon "history" %}`, `{% icon "document" %}`, usados por la Tarea 7.

- [ ] **Step 1: Añade las 4 entradas a `_PATHS`**

Mismo estilo que las 5 ya existentes (trazos simples de Feather/Lucide-like, sin librería externa): `calendar` (un rectángulo con dos líneas verticales arriba y una línea horizontal), `users` (dos círculos + dos arcos, "grupo de personas"), `history` (un círculo con una flecha curva y una manecilla de reloj), `document` (un rectángulo con la esquina doblada y 2-3 líneas horizontales dentro). Usa el mismo `viewBox="0 0 24 24"` y el mismo grosor de trazo que ya define la función `icon()` — no toques esa función, solo el diccionario.

- [ ] **Step 2: Verifica visualmente**

Levanta el servidor local y comprueba en el navegador que `{% icon "calendar" %}` (probado temporalmente en cualquier plantilla) pinta un SVG reconocible, sin errores en consola. Revierte el uso de prueba si lo añadiste en una plantilla que no toca esta tarea.

- [ ] **Step 3: Commitea**

```bash
git add apps/pacientes/templatetags/icons.py
git commit -m "feat: add calendar, users, history and document icons"
```

---

## Task 7: El Panel pasa a ser el hub (ficha del paciente + navegación + nota rápida)

**Files:**
- Modify: `backend/apps/panel/views.py` (`PanelAppView.get_context_data`)
- Modify: `backend/apps/panel/templates/panel/index.html`
- Modify: `backend/apps/seguimiento/views.py` (`NotaCreateView.form_valid`)
- Test: crea `backend/apps/panel/tests/test_views.py` si no existe ya un archivo que cubra `PanelAppView` (revisa `backend/apps/panel/tests/` primero — si ya hay uno, añade ahí).

**Interfaces:**
- Consumes: `permissions.es_principal`, `permissions.puede_registrar` (para la etiqueta de rol y para decidir si se muestra el formulario de nota rápida); iconos de la Tarea 6; `pacientes:paciente-archivar` (Tarea 3), `pacientes:cuidadores` (Tarea 4), `pacientes:auditoria`.
- Produces: contexto nuevo de `PanelAppView`: `edad` (int, calculada de `paciente.fecha_nacimiento`), `rol_actual` (uno de `"Cuidador principal"`, `"Cuidador secundario"`, `"Paciente"`), `puede_anotar` (bool, resultado de `permissions.puede_registrar`), `nota_form` (una `NotaForm` vacía).

- [ ] **Step 1: Escribe los tests que fallan**

```python
def test_panel_incluye_ficha_y_rol_del_paciente(client, principal_logueado, paciente_activo):
    resp = client.get(reverse("panel:panel-app", args=[paciente_activo.pk]))
    assert resp.status_code == 200
    assert resp.context["rol_actual"] == "Cuidador principal"
    assert resp.context["puede_anotar"] is True

def test_paciente_no_autonomo_no_puede_anotar_desde_el_panel(client, paciente_no_autonomo_logueado, paciente_no_autonomo):
    resp = client.get(reverse("panel:panel-app", args=[paciente_no_autonomo.pk]))
    assert resp.context["puede_anotar"] is False
    assert b"Guardar nota" not in resp.content
```

(Esta segunda prueba es, literalmente, la del tercer punto de "Review Focus".)

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `pytest apps/panel -k panel_incluye -v`
Expected: FAIL

- [ ] **Step 3: Implementa el contexto en `PanelAppView`**

```python
from datetime import date
from apps.pacientes.permissions import es_principal, puede_registrar
from apps.seguimiento.forms import NotaForm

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
    context["puede_anotar"] = puede_registrar(self.request.user, paciente)
    context["nota_form"] = NotaForm()
    return context
```

(El orden `paciente > principal > secundario` importa: comprobar primero si quien mira ES el paciente es más robusto que comprobar primero `es_principal`, por si algún día una cuenta de paciente tuviera también, por error de datos, una `RelacionCuidado` propia.)

- [ ] **Step 4: Añade la ficha, la navegación y la nota rápida a `panel/index.html`**

Dentro de `<style>` (el de `index.html`, NO hereda el de `base.html` porque esta plantilla no lo extiende), añade reglas para `.ficha-paciente` (una tarjeta blanca, mismo `border-radius`/`box-shadow` que `.card` de `base.html`, reusando los mismos tonos `#0F6E56`/`#E1F5EE`/`#D85A30` ya presentes ahí) y `.panel-nav` (fila de enlaces tipo pill, mismo estilo visual que `.pill` de `base.html`, redefinido aquí porque esta plantilla no carga ese CSS).

Añade `{% load icons %}` al principio del archivo. Dentro de `.panel-shell`, justo después de `.panel-topbar` y antes de `#panel-root`, añade:
```html
<div class="ficha-paciente">
  <h1>{{ paciente.nombre }}</h1>
  <p>{{ edad }} años · {{ rol_actual }}{% if not paciente.activo %} · Archivado{% endif %}</p>
  {% if paciente.condiciones_cronicas %}<p>{{ paciente.condiciones_cronicas }}</p>{% endif %}
</div>
<nav class="panel-nav">
  <a href="{% url 'seguimiento:listas' paciente.pk %}">{% icon "document" %} Seguimiento clínico</a>
  <a href="{% url 'panel:informe' paciente.pk %}">{% icon "document" %} Informe para el médico</a>
  {% if rol_actual == "Cuidador principal" %}
    <a href="{% url 'pacientes:cuidadores' paciente.pk %}">{% icon "users" %} Cuidadores y permisos</a>
    <a href="{% url 'pacientes:auditoria' paciente.pk %}">{% icon "history" %} Historial de cambios</a>
    <a href="{% url 'pacientes:paciente-archivar' paciente.pk %}">{% icon "calendar" %} {% if paciente.activo %}Archivar{% else %}Reactivar{% endif %}</a>
  {% endif %}
</nav>
{% if puede_anotar %}
<form method="post" action="{% url 'seguimiento:nota_crear' paciente.pk %}" class="nota-rapida">
  {% csrf_token %}
  {{ nota_form.as_p }}
  <input type="hidden" name="next" value="{% url 'panel:panel-app' paciente.pk %}">
  <button type="submit">Guardar nota</button>
</form>
{% endif %}
```

- [ ] **Step 5: Haz que `NotaCreateView.form_valid` respete `next`**

```python
from django.utils.http import url_has_allowed_host_and_scheme

def form_valid(self, form):
    ...  # guardado ya existente
    next_url = self.request.POST.get("next")
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={self.request.get_host()}):
        return redirect(next_url)
    return redirect(reverse("seguimiento:listas", args=[self.get_paciente().pk]))
```

- [ ] **Step 6: Corre los tests y comprueba que pasan**

Run: `pytest apps/panel apps/seguimiento -v`
Expected: PASS

- [ ] **Step 7: Verificación manual en el navegador**

Levanta el servidor, entra como `ana_cuidadora`, abre el Panel de Rosa: comprueba la ficha, la fila de navegación (con los 5 enlaces si eres principal, 2 si no), añade una nota desde ahí y confirma que te quedas en el Panel tras guardar.

- [ ] **Step 8: Commitea**

```bash
git add apps/panel/views.py apps/panel/templates/ apps/seguimiento/views.py apps/panel/tests/
git commit -m "feat: turn the Panel into the per-patient hub"
```

---

## Task 8: "Mis pacientes" → tarjetas, con los nombres ya renombrados

**Files:**
- Modify: `backend/apps/pacientes/templates/pacientes/mis_pacientes.html`
- Modify: `backend/apps/pacientes/templates/pacientes/base.html` (CSS: añadir `.patient-grid`/`.patient-card` si no caben en las clases ya existentes)
- Test: `backend/apps/pacientes/tests/test_views.py`

**Interfaces:**
- No produce ni consume interfaces nuevas: es un cambio puro de plantilla sobre datos que `MisPacientesView.get_context_data` ya expone (`filas`, cada una con `paciente` y `es_principal`).

- [ ] **Step 1: Escribe el test que falla**

```python
def test_mis_pacientes_enlaza_al_panel_por_nombre(client, principal_logueado, paciente_activo):
    resp = client.get(reverse("pacientes:mis-pacientes"))
    assert reverse("panel:panel-app", args=[paciente_activo.pk]).encode() in resp.content
    assert "Seguimiento clínico".encode() in resp.content
    assert b"Cuidadores y permisos" in resp.content
```

- [ ] **Step 2: Corre el test y comprueba que falla**

Run: `pytest apps/pacientes/tests/test_views.py -k mis_pacientes_enlaza -v`
Expected: FAIL

- [ ] **Step 3: Reescribe `mis_pacientes.html` como tarjetas**

Sustituye la `<table>` por un `<div class="patient-grid">` con un `<div class="card patient-card">` por fila: nombre del paciente como título (enlazando directamente a `panel:panel-app`, la acción principal), un estado si está archivado, y un `pill-group` con "Seguimiento clínico" (`seguimiento:listas`) e "Informe para el médico" (`panel:informe`) siempre, más "Cuidadores y permisos" (`pacientes:cuidadores`) e "Historial de cambios" (`pacientes:auditoria`) solo `{% if fila.es_principal %}`. Quita el enlace suelto "Panel" de la lista de pills (ya es el título/acción principal de la tarjeta).

En `base.html`, añade `.patient-grid { display: grid; gap: 1rem; }` y reutiliza `.card` para `.patient-card` (no dupliques estilos de tarjeta si `.card` ya sirve tal cual).

- [ ] **Step 4: Corre el test y comprueba que pasa**

Run: `pytest apps/pacientes/tests/test_views.py -v`
Expected: PASS (toda la suite de la app — por si algún test viejo buscaba la palabra "Listas" o la tabla)

- [ ] **Step 5: Verificación manual**

Capturas de "Mis pacientes" en el navegador, confirmando que se ve bien con 1 y con 2+ pacientes (el usuario `ana_cuidadora`/`lucia_cuidadora` del seed sirven para esto).

- [ ] **Step 6: Commitea**

```bash
git add apps/pacientes/templates/ apps/pacientes/tests/test_views.py
git commit -m "style: turn Mis pacientes into a card grid with clearer labels"
```

---

## Task 9: `services.adherencia_tendencia`

**Files:**
- Modify: `backend/apps/seguimiento/services.py` (añadir al final; generaliza `_adherencia_en_periodo`)
- Test: `backend/apps/seguimiento/tests/test_services.py`

**Interfaces:**
- Consumes: `_adherencia_en_periodo` (ya existe, función privada del mismo módulo).
- Produces: `adherencia_tendencia(paciente) -> str`, uno de `"mejor"` / `"igual"` / `"peor"`, usado por la Tarea 10.

- [ ] **Step 1: Escribe los tests que fallan**

```python
def test_tendencia_mejor_cuando_sube_mas_de_5_puntos(paciente_con_historial_creciente):
    assert services.adherencia_tendencia(paciente_con_historial_creciente) == "mejor"

def test_tendencia_peor_cuando_baja_mas_de_5_puntos(paciente_con_historial_decreciente):
    assert services.adherencia_tendencia(paciente_con_historial_decreciente) == "peor"

def test_tendencia_igual_dentro_del_margen_de_5_puntos(paciente_con_historial_estable):
    assert services.adherencia_tendencia(paciente_con_historial_estable) == "igual"

def test_tendencia_igual_sin_horarios_en_el_periodo_anterior(paciente_sin_historial_previo):
    assert services.adherencia_tendencia(paciente_sin_historial_previo) == "igual"
```

(Construye las fixtures con `factories.py` igual que ya hace `test_services.py` para los tests de `_adherencia_en_periodo` — reutiliza ese mismo patrón de `MedicacionFactory`/`RegistroToma` con fechas relativas a `timezone.localdate()`.)

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `pytest apps/seguimiento/tests/test_services.py -k tendencia -v`
Expected: FAIL (`AttributeError`)

- [ ] **Step 3: Generaliza `_adherencia_en_periodo` e implementa `adherencia_tendencia`**

Añade un parámetro `hasta=None` a `_adherencia_en_periodo(paciente, dias, hasta=None)`: si `hasta` es `None`, usa `timezone.localdate()` como fin de ventana (comportamiento idéntico al actual); si no, usa `hasta` como el día final de la ventana de `dias` días. Las dos llamadas ya existentes (`adherencia_ultimos_7_dias`, `adherencia_ultimo_mes`) no cambian su propia firma pública, solo pasan a invocar la versión generalizada sin el nuevo argumento.

```python
def adherencia_tendencia(paciente):
    """Compara la adherencia de los últimos 7 días con la de los 7 días
    anteriores a esos (días 8-14). Un margen de ±5 puntos cuenta como
    "igual" -- evita que una diferencia de un par de décimas, fruto del
    redondeo, se lea como una mejora o un empeoramiento real."""
    actual = _adherencia_en_periodo(paciente, 7)
    today = timezone.localdate()
    anterior = _adherencia_en_periodo(paciente, 7, hasta=today - timedelta(days=7))
    diferencia = actual - anterior
    if diferencia > 5:
        return "mejor"
    if diferencia < -5:
        return "peor"
    return "igual"
```

- [ ] **Step 4: Corre los tests y comprueba que pasan**

Run: `pytest apps/seguimiento/tests/test_services.py -v`
Expected: PASS (toda la suite del módulo, por el cambio de firma de `_adherencia_en_periodo`)

- [ ] **Step 5: Commitea**

```bash
git add apps/seguimiento/services.py apps/seguimiento/tests/test_services.py
git commit -m "feat: add adherencia_tendencia comparing this week to the last"
```

---

## Task 10: API del panel — varias citas próximas + tendencia de adherencia

**Files:**
- Modify: `backend/apps/panel/serializers.py`
- Modify: `backend/apps/panel/views_api.py:29-74` (`PanelDiaView`)
- Test: `backend/apps/panel/tests/test_api_panel.py`

**Interfaces:**
- Consumes: `services.adherencia_tendencia` (Tarea 9).
- Produces: `PanelDiaSerializer` con `proximas_citas` (lista, hasta 3) en vez de `proxima_cita` (objeto u `null`), y un campo nuevo `adherencia_tendencia` (string). **Rompe el contrato anterior a propósito** — el único consumidor es `Panel.jsx` (Tarea 11), que se actualiza en la misma ronda.

- [ ] **Step 1: Escribe los tests que fallan**

```python
def test_panel_devuelve_hasta_3_proximas_citas(api_client_principal, paciente_con_4_citas_futuras):
    resp = api_client_principal.get(reverse("panel-dia", args=[paciente_con_4_citas_futuras.pk]))
    assert len(resp.data["proximas_citas"]) == 3

def test_panel_devuelve_lista_vacia_sin_citas(api_client_principal, paciente_sin_citas):
    resp = api_client_principal.get(reverse("panel-dia", args=[paciente_sin_citas.pk]))
    assert resp.data["proximas_citas"] == []

def test_panel_incluye_tendencia_de_adherencia(api_client_principal, paciente_activo):
    resp = api_client_principal.get(reverse("panel-dia", args=[paciente_activo.pk]))
    assert resp.data["adherencia_tendencia"] in {"mejor", "igual", "peor"}
```

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `pytest apps/panel/tests/test_api_panel.py -v`
Expected: FAIL (`KeyError: 'proximas_citas'`)

- [ ] **Step 3: Implementa el cambio**

En `serializers.py`, sustituye `proxima_cita = CitaSerializer(allow_null=True)` por `proximas_citas = CitaSerializer(many=True)`.

En `views_api.py`, dentro de `PanelDiaView.get`, cambia la consulta de `proxima_cita` (con `.first()`) por:
```python
proximas_citas = Cita.objects.filter(
    paciente=paciente, fecha_hora__gte=ahora, fecha_hora__lte=ahora + timedelta(days=7)
).order_by("fecha_hora")[:3]
```
y añade `"adherencia_tendencia": services.adherencia_tendencia(paciente)` al diccionario `data`, con la clave `"proximas_citas"` (no `"proxima_cita"`) apuntando a la nueva consulta.

- [ ] **Step 4: Corre los tests y comprueba que pasan**

Run: `pytest apps/panel -v`
Expected: PASS

- [ ] **Step 5: Commitea**

```bash
git add apps/panel/serializers.py apps/panel/views_api.py apps/panel/tests/test_api_panel.py
git commit -m "feat: return up to 3 upcoming appointments and an adherence trend"
```

---

## Task 11: Deshacer una toma (API)

**Files:**
- Modify: `backend/apps/seguimiento/views_api.py:127-154` (`RegistrarTomaView`)
- Test: `backend/apps/seguimiento/tests/test_api_registro_toma.py`

**Interfaces:**
- Produces: `DELETE /api/horarios/<id>/registrar/` (mismo recurso, mismo `permission_classes` que el `POST` ya existente).

- [ ] **Step 1: Escribe los tests que fallan**

```python
def test_puedes_deshacer_tu_propia_toma_de_hoy(api_client_principal, horario_con_toma_de_hoy_del_principal):
    resp = api_client_principal.delete(reverse("horario-registrar-toma", args=[horario_con_toma_de_hoy_del_principal.pk]))
    assert resp.status_code == 204
    assert not RegistroToma.objects.filter(horario=horario_con_toma_de_hoy_del_principal, fecha=timezone.localdate()).exists()

def test_no_puedes_deshacer_la_toma_de_otro_cuidador(api_client_secundario, horario_con_toma_de_hoy_del_principal):
    resp = api_client_secundario.delete(reverse("horario-registrar-toma", args=[horario_con_toma_de_hoy_del_principal.pk]))
    assert resp.status_code == 404
    assert RegistroToma.objects.filter(horario=horario_con_toma_de_hoy_del_principal).exists()

def test_no_puedes_deshacer_una_toma_de_ayer(api_client_principal, horario_con_toma_de_ayer_del_principal):
    resp = api_client_principal.delete(reverse("horario-registrar-toma", args=[horario_con_toma_de_ayer_del_principal.pk]))
    assert resp.status_code == 404
    assert RegistroToma.objects.filter(horario=horario_con_toma_de_ayer_del_principal).exists()

def test_deshacer_sin_toma_registrada_da_404(api_client_principal, horario_sin_toma_hoy):
    resp = api_client_principal.delete(reverse("horario-registrar-toma", args=[horario_sin_toma_hoy.pk]))
    assert resp.status_code == 404
```

(La segunda prueba es la del segundo punto de "Review Focus" aplicado a este endpoint; la tercera es, literalmente, el cuarto punto de "Review Focus".)

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `pytest apps/seguimiento/tests/test_api_registro_toma.py -k deshacer -v`
Expected: FAIL (405 Method Not Allowed)

- [ ] **Step 3: Implementa `RegistrarTomaView.delete`**

```python
def delete(self, request, pk):
    horario = get_object_or_404(Horario, pk=pk)
    paciente = horario.medicacion.paciente
    self.check_object_permissions(request, paciente)

    registro = RegistroToma.objects.filter(
        horario=horario,
        fecha=timezone.localdate(),
        registrado_por=request.user,
    ).first()
    if registro is None:
        return Response(status=status.HTTP_404_NOT_FOUND)
    registro.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
```

(El filtro por `registrado_por=request.user` Y `fecha=timezone.localdate()` a la vez es lo que implementa literalmente la regla del spec "solo la tuya, de hoy" — no hace falta ninguna comprobación adicional de "es la última", porque `RegistroToma` tiene `unique_together = ("horario", "fecha")`: solo puede existir una fila por horario y día, así que "la de hoy" y "la última de hoy" son, por construcción, la misma fila.)

Añade `from django.utils import timezone` si no está ya importado en el módulo.

- [ ] **Step 4: Corre los tests y comprueba que pasan**

Run: `pytest apps/seguimiento -v`
Expected: PASS

- [ ] **Step 5: Commitea**

```bash
git add apps/seguimiento/views_api.py apps/seguimiento/tests/test_api_registro_toma.py
git commit -m "feat: allow undoing your own registered dose from today"
```

---

## Task 12: Frontend — próximas citas, tendencia, esqueleto de carga, deshacer

**Files:**
- Modify: `frontend/src/api.js`
- Modify: `frontend/src/Panel.jsx`
- Modify: `frontend/src/Panel.css`
- Modify: `frontend/src/Panel.test.jsx`

**Interfaces:**
- Consumes: `proximas_citas` (lista) y `adherencia_tendencia` (string) de `GET /api/pacientes/<id>/panel/` (Tarea 10); `DELETE /api/horarios/<id>/registrar/` (Tarea 11).
- Produces: `undoRegistrarToma(horarioId)` en `api.js`, mismo patrón que `registrarToma`.

- [ ] **Step 1: Escribe los tests que fallan en `Panel.test.jsx`**

```jsx
test("pinta hasta 3 proximas citas", async () => {
  // mock de getPanel devolviendo proximas_citas: [cita1, cita2, cita3]
  // assert: aparecen las 3 en el documento
});

test("muestra la tendencia de adherencia junto al porcentaje", async () => {
  // mock con adherencia_tendencia: "mejor"
  // assert: aparece un indicador (texto o icono) de "mejor"
});

test("el boton Deshacer aparece tras registrar y desaparece tras usarlo", async () => {
  // registrarToma resuelve con {horario_id, farmaco, hora}
  // tras handleRegistrar: aparece "Deshacer" junto a la toma movida
  // click en Deshacer -> llama a undoRegistrarToma(horarioId) -> la toma vuelve a tomas_pendientes
});
```

(Sigue el patrón de mocks ya usado en `Panel.test.jsx` para `getPanel`/`registrarToma` — mismo `vi.mock("./api.js", ...)`.)

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `npm test -- Panel.test.jsx`
Expected: FAIL

- [ ] **Step 3: Implementa `undoRegistrarToma` en `api.js`**

```javascript
export async function undoRegistrarToma(horarioId) {
  return fetch(`/api/horarios/${horarioId}/registrar/`, {
    method: "DELETE",
    credentials: "include",
    headers: { "X-CSRFToken": getCsrfToken() },
  });
}
```

- [ ] **Step 4: Actualiza `Panel.jsx`**

- Sección "Próxima cita" → "Próximas citas": itera `panel.proximas_citas` (antes `panel.proxima_cita` único), mismo formato de línea que ya existe, una por cita; "Ninguna." si la lista está vacía.
- Junto al porcentaje de adherencia, añade una etiqueta/flecha según `panel.adherencia_tendencia` (p. ej. "↑ mejor que la semana pasada" / "→ igual" / "↓ peor que la semana pasada").
- Nuevo estado `const [ultimaRegistrada, setUltimaRegistrada] = useState(null)`. En `handleRegistrar`, tras el POST exitoso, además de quitar la toma de `tomas_pendientes`, guarda `{ horarioId, farmaco: toma.farmaco, hora: toma.hora }` en `ultimaRegistrada`. Pinta un botón "Deshacer" junto a esa toma (fuera de la lista de pendientes, p. ej. debajo de la sección) mientras `ultimaRegistrada` no sea `null`. Al pulsarlo: llama a `undoRegistrarToma(ultimaRegistrada.horarioId)`; si `response.ok`, vuelve a añadir la toma a `tomas_pendientes` (con los mismos `horario_id`/`farmaco`/`hora` guardados) y limpia `ultimaRegistrada`; si falla, muestra un error igual que ya hace `tomaErrors` para el registro.
- Reemplaza el texto `<p>Cargando panel del dia...</p>` por un esqueleto: 3-4 `<div className="skeleton-line">` (o similar) mientras `panel` es `null` y no hay `loadError`.

- [ ] **Step 5: Añade los estilos del esqueleto en `Panel.css`**

Una animación CSS simple de opacidad pulsante sobre bloques grises (`background: #e0e0e0` o similar, usando los tonos ya presentes en la paleta del proyecto si encajan mejor).

- [ ] **Step 6: Corre los tests y comprueba que pasan**

Run: `npm test -- Panel.test.jsx`
Expected: PASS

- [ ] **Step 7: Build y verificación manual**

`npm run build` en `frontend/`; levanta el servidor Django y comprueba en el navegador: varias citas se listan, la tendencia se ve, el esqueleto aparece brevemente al cargar, y "Deshacer" funciona de verdad (registra una toma, deshazla, comprueba que vuelve a la lista de pendientes).

- [ ] **Step 8: Commitea**

```bash
git add frontend/src/
git commit -m "feat: show multiple appointments, adherence trend, skeleton loading and undo"
```

---

## Task 13: Filtro de notas por rango de fechas

**Files:**
- Modify: `backend/apps/seguimiento/services.py` (nueva función)
- Modify: `backend/apps/seguimiento/views.py` (`SeguimientoListasView`)
- Modify: `backend/apps/seguimiento/views_api.py:157-186` (`NotaListCreateView.get`)
- Modify: `backend/apps/seguimiento/templates/seguimiento/listas.html`
- Test: `backend/apps/seguimiento/tests/test_views.py`, `backend/apps/seguimiento/tests/test_api_nota.py`

**Interfaces:**
- No produce interfaces nuevas: `desde`/`hasta` son parámetros de querystring opcionales, ya con valor por defecto (sin filtro).

- [ ] **Step 1: Escribe los tests que fallan**

```python
def test_filtro_de_notas_por_fecha_en_la_api(api_client_principal, paciente_con_notas_de_varios_dias):
    resp = api_client_principal.get(
        reverse("nota-list-create", args=[paciente_con_notas_de_varios_dias.pk]),
        {"desde": "2026-11-01", "hasta": "2026-11-05"},
    )
    assert all("2026-11-01" <= n["creado_en"][:10] <= "2026-11-05" for n in resp.data)

def test_filtro_con_rango_invertido_no_rompe_la_vista(api_client_principal, paciente_activo):
    resp = api_client_principal.get(
        reverse("nota-list-create", args=[paciente_activo.pk]),
        {"desde": "2026-11-10", "hasta": "2026-11-01"},
    )
    assert resp.status_code == 200
    assert resp.data == []

def test_filtro_con_fecha_mal_formada_se_ignora(api_client_principal, paciente_activo):
    resp = api_client_principal.get(
        reverse("nota-list-create", args=[paciente_activo.pk]),
        {"desde": "no-es-una-fecha"},
    )
    assert resp.status_code == 200
```

(La segunda y la tercera prueba son, literalmente, el quinto punto de "Review Focus".)

- [ ] **Step 2: Corre los tests y comprueba que fallan**

Run: `pytest apps/seguimiento/tests/test_api_nota.py -k filtro -v`
Expected: FAIL (el filtro no existe)

- [ ] **Step 3: Implementa el filtro, compartido por API y plantilla**

En `services.py`:
```python
from django.utils.dateparse import parse_date

def filtrar_notas_por_fecha(queryset, desde=None, hasta=None):
    """Aplica un filtro opcional de rango de fechas sobre `creado_en`.
    Una fecha mal formada se ignora (no se aplica ese límite); si el
    rango queda invertido (`desde` > `hasta`), Django simplemente no
    encuentra nada, sin lanzar ningún error."""
    if desde:
        parsed = parse_date(desde)
        if parsed:
            queryset = queryset.filter(creado_en__date__gte=parsed)
    if hasta:
        parsed = parse_date(hasta)
        if parsed:
            queryset = queryset.filter(creado_en__date__lte=parsed)
    return queryset
```

En `NotaListCreateView.get` y en `SeguimientoListasView.get_context_data` (sobre el queryset de notas antes de pasarlo al contexto), llama a `services.filtrar_notas_por_fecha(notas, request.GET.get("desde"), request.GET.get("hasta"))`.

En `listas.html`, añade sobre la sección de Notas un `<form method="get">` con dos `<input type="date" name="desde">`/`name="hasta"` y un botón "Filtrar", preservando los valores ya elegidos (`value="{{ request.GET.desde }}"`).

- [ ] **Step 4: Corre los tests y comprueba que pasan**

Run: `pytest apps/seguimiento -v`
Expected: PASS

- [ ] **Step 5: Commitea**

```bash
git add apps/seguimiento/services.py apps/seguimiento/views.py apps/seguimiento/views_api.py apps/seguimiento/templates/ apps/seguimiento/tests/
git commit -m "feat: filter notes by date range"
```

---

## Final Review (whole branch)

Tras la Tarea 13, sigue el paso de revisión final de todo el branch que ya define
`superpowers:subagent-driven-development` / `superpowers:executing-plans` (fix
loop con tope de 5 rondas, igual que en la construcción original) antes de
`superpowers:finishing-a-development-branch`. No es una tarea aparte de este plan.
