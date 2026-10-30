# Cuidado Compartido Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and deploy the Cuidado Compartido PFM — a Django + React app for families
to coordinate medication, notes and appointments for a chronically ill relative, with
per-patient dynamic permissions and an immutable audit trail.

**Architecture:** Django monolith (session auth, server-rendered templates for all
management screens) with a Django REST Framework API layer. React (Vite) renders a
single `/panel/` dashboard that consumes that API. Two Django apps split by domain
(`pacientes`, `seguimiento`) plus a thin `panel` app for the cross-cutting dashboard,
printable report and React entrypoint.

**Tech Stack:** Python 3.12, Django 5.2 LTS, Django REST Framework, PostgreSQL,
argon2-cffi, django-environ, React 18 (Vite), pytest-django.

**Spec:** [docs/superpowers/specs/2026-10-30-cuidado-compartido-design.md](../specs/2026-10-30-cuidado-compartido-design.md)

## Global Constraints

- Django 5.2 LTS, Python 3.12, PostgreSQL in every environment (spec §6).
- Django REST Framework for the API; session auth + CSRF token, no JWT (spec §6).
- Password hashing: Argon2 via `argon2-cffi` (spec §6, §7).
- Secrets only via `django-environ` reading `.env`; never committed (spec §6, §7).
- No Celery/cron/background worker anywhere — "tomas pendientes" are always computed
  on read, never pre-created (spec §3, §9).
- FKs that carry historical attribution (`registrado_por`, `Nota.autor`) use
  `on_delete=models.PROTECT`; `User` accounts are deactivated (`is_active=False`),
  never deleted (spec §3).
- `Nota` is immutable: create and soft-delete (`eliminada`) only, no update endpoint
  (spec §3, §9).
- No email-based invitation flow: a cuidador principal creates secondary caregiver
  accounts directly with a provisional password (spec §4, §9).
- Informe exportable is a printable HTML view (`@media print`), no server-side PDF
  library (spec §8, §9).
- Exactly the 8 functionalities in spec §4 — no additional user-facing feature.
- Every permission check happens at the API/view layer against `RelacionCuidado`,
  never only in the UI (spec §5, §7).
- Tests via Django's test runner (`pytest-django` optional convenience, not required).

## Review Focus

- A cuidador of patient A hitting an endpoint with patient B's id must get a 403/404,
  never patient B's data — cross-patient isolation (spec §2, §5). Covered in Task 8
  and spot-checked in Tasks 9, 11, 12, 13.
- A `Paciente` with `puede_autogestionarse=False` must be rejected by the API itself
  (not just a hidden UI button) when trying to register a toma or a nota (spec §5).
  Covered in Tasks 11 and 12.
- A `Medicacion` whose `fecha_fin` has passed, or that is `activa=False`, must never
  appear in "tomas pendientes de hoy" and must reject new `RegistroToma` creation
  (spec §3, §9). Covered in Task 5.
- `Nota` has no update endpoint at all, and its soft-delete is restricted to the
  cuidador principal — verified as a 404/405 on PUT/PATCH, not just "the UI doesn't
  show an edit button" (spec §3). Covered in Task 6.
- Revoking a secondary caregiver's access (`RelacionCuidado.activo=False`) must keep
  every `RegistroToma`/`Nota` they created intact, while blocking any further access
  from that moment on (spec §3, §9). Covered in Task 9.

---

## Task 1: Django project scaffolding

**Files:**
- Create: `backend/manage.py`
- Create: `backend/config/settings/__init__.py`
- Create: `backend/config/settings/base.py`
- Create: `backend/config/settings/dev.py`
- Create: `backend/config/settings/prod.py`
- Create: `backend/config/urls.py`
- Create: `backend/config/wsgi.py`
- Create: `backend/requirements.txt`
- Create: `backend/requirements-dev.txt`
- Create: `backend/.env.example`
- Create: `backend/.gitignore`
- Test: `backend/config/tests/test_settings.py`

**Interfaces:**
- Produces: `DJANGO_SETTINGS_MODULE` resolves to `config.settings.dev` locally and
  `config.settings.prod` in production (read from `DJANGO_ENV` env var in
  `config/settings/__init__.py`). `base.py` defines `INSTALLED_APPS` (including
  `rest_framework`, placeholders for `apps.pacientes`, `apps.seguimiento`,
  `apps.panel` added in later tasks), `AUTH_PASSWORD_HASHERS` with Argon2 first,
  `DATABASES` read via `environ.Env`.

- [ ] **Step 1: Write the failing test**

```python
# backend/config/tests/test_settings.py
from django.conf import settings

def test_argon2_is_primary_hasher():
    assert settings.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.Argon2PasswordHasher"

def test_debug_is_false_by_default_in_prod_settings():
    # imported directly, not via DJANGO_SETTINGS_MODULE, to check the raw default
    from config.settings import prod
    assert prod.DEBUG is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/config/tests/test_settings.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'config'`)

- [ ] **Step 3: Scaffold the Django project and settings**

`django-admin startproject config backend` then split `config/settings.py` into
`base.py` / `dev.py` / `prod.py` as described above. `base.py` reads `SECRET_KEY`,
`DATABASE_URL` and `DEBUG` via `environ.Env(DEBUG=(bool, False))` from a `.env` file
(`environ.Env.read_env()`), never hardcoded. `requirements.txt` pins: `django`,
`djangorestframework`, `psycopg[binary]`, `argon2-cffi`, `django-environ`,
`whitenoise`. `requirements-dev.txt` adds `pytest`, `pytest-django`. `.env.example`
documents `SECRET_KEY`, `DATABASE_URL`, `DEBUG`, `DJANGO_ENV`, `ALLOWED_HOSTS` with
dummy values. `.gitignore` excludes `.env`, `__pycache__/`, `*.pyc`, `/staticfiles/`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/config/tests/test_settings.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/
git commit -m "chore: scaffold Django project with split settings"
```

---

## Task 2: Paciente, RelacionCuidado models and domain permission helpers

**Files:**
- Create: `backend/apps/pacientes/__init__.py`
- Create: `backend/apps/pacientes/apps.py`
- Create: `backend/apps/pacientes/models.py`
- Create: `backend/apps/pacientes/permissions.py`
- Create: `backend/apps/pacientes/migrations/0001_initial.py` (generated)
- Test: `backend/apps/pacientes/tests/test_models.py`
- Test: `backend/apps/pacientes/tests/test_permissions.py`
- Modify: `backend/config/settings/base.py` (add `apps.pacientes` to `INSTALLED_APPS`)

**Interfaces:**
- Produces: `Paciente` model — fields `usuario` (OneToOneField to `User`), `nombre`
  (CharField), `fecha_nacimiento` (DateField), `condiciones_cronicas` (TextField,
  blank), `puede_autogestionarse` (BooleanField, default `False`), `activo`
  (BooleanField, default `True`).
- Produces: `RelacionCuidado` model — fields `cuidador` (FK `User`,
  `on_delete=PROTECT`), `paciente` (FK `Paciente`, `on_delete=PROTECT`), `rol`
  (CharField with `TextChoices` `PRINCIPAL="principal"`, `SECUNDARIO="secundario"`),
  `activo` (BooleanField, default `True`), `creado_en` (DateTimeField,
  `auto_now_add=True`).
- Produces: `permissions.relacion_activa(user: User, paciente: Paciente) ->
  RelacionCuidado | None`, `permissions.es_principal(user: User, paciente: Paciente)
  -> bool`, `permissions.es_cuidador(user: User, paciente: Paciente) -> bool`,
  `permissions.puede_registrar(user: User, paciente: Paciente) -> bool` (true if
  `es_cuidador` is true, OR user is the patient themself and
  `paciente.puede_autogestionarse` is true).
- Consumes: nothing (first domain app).

- [ ] **Step 1: Write the failing tests**

```python
# backend/apps/pacientes/tests/test_models.py
def test_relacion_cuidado_allows_two_principals_for_same_patient(django_user_model):
    paciente = PacienteFactory()
    u1, u2 = django_user_model.objects.create_user("a"), django_user_model.objects.create_user("b")
    RelacionCuidado.objects.create(cuidador=u1, paciente=paciente, rol=RelacionCuidado.Rol.PRINCIPAL)
    RelacionCuidado.objects.create(cuidador=u2, paciente=paciente, rol=RelacionCuidado.Rol.PRINCIPAL)
    assert RelacionCuidado.objects.filter(paciente=paciente, rol="principal").count() == 2

def test_deleting_user_with_history_is_protected(django_user_model):
    # on_delete=PROTECT must raise, not cascade-delete the caregiver's history
    ...
```

```python
# backend/apps/pacientes/tests/test_permissions.py
def test_puede_registrar_true_for_active_secundario():
    ...
def test_puede_registrar_false_for_revoked_relacion():
    ...
def test_puede_registrar_false_for_patient_without_autonomia():
    ...
def test_puede_registrar_true_for_patient_with_autonomia_for_themselves_only():
    ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/pacientes/tests/ -v`
Expected: FAIL (`ImportError`/`ModuleNotFoundError`)

- [ ] **Step 3: Implement the models and migration**

Define `Paciente` and `RelacionCuidado` as specified above in
`backend/apps/pacientes/models.py`. Run `python manage.py makemigrations pacientes`
to generate `0001_initial.py`.

- [ ] **Step 4: Implement the permission helpers**

Implement the four functions in `backend/apps/pacientes/permissions.py` exactly as
specified in Interfaces. `relacion_activa` queries
`RelacionCuidado.objects.filter(cuidador=user, paciente=paciente, activo=True).first()`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest backend/apps/pacientes/tests/ -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/apps/pacientes/ backend/config/settings/base.py
git commit -m "feat: add Paciente, RelacionCuidado models and permission helpers"
```

---

## Task 3: LogAuditoria model and registration helper

**Files:**
- Modify: `backend/apps/pacientes/models.py` (add `LogAuditoria`)
- Modify: `backend/apps/pacientes/permissions.py` (add `registrar_auditoria`)
- Create: `backend/apps/pacientes/migrations/0002_logauditoria.py` (generated)
- Test: `backend/apps/pacientes/tests/test_auditoria.py`

**Interfaces:**
- Consumes: `Paciente`, `User` (Task 2).
- Produces: `LogAuditoria` model — `actor` (FK `User`, `on_delete=PROTECT`),
  `paciente` (FK `Paciente`, `on_delete=PROTECT`), `accion` (CharField,
  `TextChoices`: `INVITAR_CUIDADOR`, `RETIRAR_CUIDADOR`, `CAMBIAR_AUTONOMIA`,
  `ARCHIVAR_PACIENTE`), `detalle` (TextField, blank), `creado_en` (DateTimeField,
  `auto_now_add=True`).
- Produces: `permissions.registrar_auditoria(actor: User, paciente: Paciente, accion:
  str, detalle: str = "") -> LogAuditoria`. Later tasks call this every time one of
  the four sensitive actions happens — no other code creates a `LogAuditoria` row
  directly.

- [ ] **Step 1: Write the failing test**

```python
def test_registrar_auditoria_persists_actor_accion_and_detalle():
    log = registrar_auditoria(actor=cuidador, paciente=paciente,
                               accion=LogAuditoria.Accion.CAMBIAR_AUTONOMIA,
                               detalle="True -> False")
    assert log.pk is not None
    assert log.actor == cuidador and log.accion == "cambiar_autonomia"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/apps/pacientes/tests/test_auditoria.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `LogAuditoria` and `registrar_auditoria`**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/apps/pacientes/tests/test_auditoria.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/pacientes/
git commit -m "feat: add LogAuditoria model and registrar_auditoria helper"
```

---

## Task 4: Medicacion and Horario models

**Files:**
- Create: `backend/apps/seguimiento/__init__.py`
- Create: `backend/apps/seguimiento/apps.py`
- Create: `backend/apps/seguimiento/models.py`
- Create: `backend/apps/seguimiento/migrations/0001_initial.py` (generated)
- Test: `backend/apps/seguimiento/tests/test_models.py`
- Modify: `backend/config/settings/base.py` (add `apps.seguimiento`)

**Interfaces:**
- Consumes: `Paciente` (Task 2).
- Produces: `Medicacion` — `paciente` (FK, `on_delete=PROTECT`), `farmaco`
  (CharField), `dosis` (CharField), `fecha_inicio` (DateField), `fecha_fin`
  (DateField, null=True, blank=True), `activa` (BooleanField, default `True`).
- Produces: `Horario` — `medicacion` (FK `Medicacion`, `on_delete=PROTECT`), `hora`
  (TimeField).

- [ ] **Step 1: Write the failing test**

```python
def test_medicacion_without_fecha_fin_is_indefinida():
    m = MedicacionFactory(fecha_fin=None)
    assert m.fecha_fin is None

def test_horario_requires_medicacion():
    with pytest.raises(IntegrityError):
        Horario.objects.create(hora="08:00")  # no medicacion
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/apps/seguimiento/tests/test_models.py -v`
Expected: FAIL

- [ ] **Step 3: Implement the models and migration**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/apps/seguimiento/tests/test_models.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/seguimiento/ backend/config/settings/base.py
git commit -m "feat: add Medicacion and Horario models"
```

---

## Task 5: RegistroToma model and pending-doses/adherence service

**Files:**
- Modify: `backend/apps/seguimiento/models.py` (add `RegistroToma`)
- Create: `backend/apps/seguimiento/services.py`
- Create: `backend/apps/seguimiento/migrations/0002_registrotoma.py` (generated)
- Test: `backend/apps/seguimiento/tests/test_registro_toma.py`
- Test: `backend/apps/seguimiento/tests/test_services.py`

**Interfaces:**
- Consumes: `Medicacion`, `Horario` (Task 4); `Paciente` (Task 2).
- Produces: `RegistroToma` — `horario` (FK `Horario`, `on_delete=PROTECT`), `fecha`
  (DateField), `tomada` (BooleanField, default `True`), `fecha_hora_registro`
  (DateTimeField, `auto_now_add=True`), `registrado_por` (FK `User`,
  `on_delete=PROTECT`). `unique_together = ("horario", "fecha")`.
- Produces: `services.tomas_pendientes_hoy(paciente: Paciente) -> list[dict]` — one
  dict per `Horario` of an active `Medicacion` (not past `fecha_fin`, not before
  `fecha_inicio`) of that patient with no `RegistroToma` for today; each dict has
  keys `horario_id`, `farmaco`, `hora`.
- Produces: `services.adherencia_ultimos_7_dias(paciente: Paciente) -> float` —
  `tomadas / esperadas * 100`, rounded to 1 decimal; `0.0` if nothing was expected.
- Produces: `services.registrar_toma(horario: Horario, usuario: User, fecha:
  date | None = None) -> RegistroToma` — raises `django.core.exceptions.ValidationError`
  if a `RegistroToma` already exists for that `(horario, fecha)`, or if the
  medication's `fecha_fin` has passed. Does not check caller permission — that is
  the API layer's job (Task 11).

- [ ] **Step 1: Write the failing tests**

```python
# test_services.py
def test_tomas_pendientes_hoy_excludes_medicacion_vencida():
    medicacion_vencida = MedicacionFactory(fecha_fin=date.today() - timedelta(days=1))
    HorarioFactory(medicacion=medicacion_vencida, hora="08:00")
    assert tomas_pendientes_hoy(medicacion_vencida.paciente) == []

def test_tomas_pendientes_hoy_excludes_already_registered():
    horario = HorarioFactory()
    registrar_toma(horario, usuario=UserFactory())
    assert tomas_pendientes_hoy(horario.medicacion.paciente) == []

def test_adherencia_ultimos_7_dias_computes_percentage():
    # 1 horario diario, 7 días esperados, 5 registradas -> 71.4
    ...

def test_registrar_toma_rejects_duplicate_for_same_day():
    horario = HorarioFactory()
    registrar_toma(horario, usuario=UserFactory())
    with pytest.raises(ValidationError):
        registrar_toma(horario, usuario=UserFactory())
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/seguimiento/tests/test_services.py backend/apps/seguimiento/tests/test_registro_toma.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `RegistroToma` and the migration**

- [ ] **Step 4: Implement the three service functions in `services.py`**

Approach: `tomas_pendientes_hoy` queries `Horario.objects.filter(medicacion__paciente=paciente, medicacion__activa=True, medicacion__fecha_inicio__lte=today).exclude(medicacion__fecha_fin__lt=today)` then excludes any with an existing `RegistroToma` for `fecha=today` via `.exclude(registrotoma__fecha=today)`. `adherencia_ultimos_7_dias` sums expected slots per day over the last 7 days (same active-medication query, multiplied by 7) versus actual `RegistroToma.objects.filter(horario__medicacion__paciente=paciente, fecha__gte=today-6days, tomada=True).count()`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest backend/apps/seguimiento/tests/test_services.py backend/apps/seguimiento/tests/test_registro_toma.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/apps/seguimiento/
git commit -m "feat: add RegistroToma model and pending-doses/adherence services"
```

---

## Task 6: Nota model (immutable)

**Files:**
- Modify: `backend/apps/seguimiento/models.py` (add `Nota`)
- Create: `backend/apps/seguimiento/migrations/0003_nota.py` (generated)
- Test: `backend/apps/seguimiento/tests/test_nota.py`

**Interfaces:**
- Consumes: `Paciente` (Task 2).
- Produces: `Nota` — `paciente` (FK, `on_delete=PROTECT`), `autor` (FK `User`,
  `on_delete=PROTECT`), `texto` (TextField), `creado_en` (DateTimeField,
  `auto_now_add=True`), `eliminada` (BooleanField, default `False`). No
  `editado_en` field — the model intentionally exposes no update path.

- [ ] **Step 1: Write the failing test**

```python
def test_nota_has_no_auto_now_updated_field():
    assert not hasattr(Nota, "editado_en")

def test_soft_deleted_nota_is_excluded_by_default_manager_query():
    nota = NotaFactory(eliminada=True)
    assert nota not in Nota.objects.filter(eliminada=False)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/apps/seguimiento/tests/test_nota.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `Nota` and the migration**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/apps/seguimiento/tests/test_nota.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/seguimiento/
git commit -m "feat: add immutable Nota model"
```

---

## Task 7: Cita model

**Files:**
- Modify: `backend/apps/seguimiento/models.py` (add `Cita`)
- Create: `backend/apps/seguimiento/migrations/0004_cita.py` (generated)
- Test: `backend/apps/seguimiento/tests/test_cita.py`

**Interfaces:**
- Consumes: `Paciente` (Task 2).
- Produces: `Cita` — `paciente` (FK, `on_delete=PROTECT`), `motivo` (CharField),
  `fecha_hora` (DateTimeField), `lugar` (CharField, blank), `acompana` (CharField,
  blank — free text, who is taking the patient).

- [ ] **Step 1: Write the failing test**

```python
def test_cita_orders_by_fecha_hora_ascending():
    paciente = PacienteFactory()
    lejana = CitaFactory(paciente=paciente, fecha_hora=timezone.now() + timedelta(days=30))
    cercana = CitaFactory(paciente=paciente, fecha_hora=timezone.now() + timedelta(days=1))
    assert list(Cita.objects.filter(paciente=paciente)) == [cercana, lejana]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/apps/seguimiento/tests/test_cita.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `Cita` with `class Meta: ordering = ["fecha_hora"]`, and the migration**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/apps/seguimiento/tests/test_cita.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/seguimiento/
git commit -m "feat: add Cita model"
```

---

## Task 8: DRF setup and object-level permission classes

**Files:**
- Modify: `backend/config/settings/base.py` (`REST_FRAMEWORK` dict: session auth,
  `DEFAULT_PERMISSION_CLASSES = ["rest_framework.permissions.IsAuthenticated"]`)
- Create: `backend/apps/pacientes/api_permissions.py`
- Test: `backend/apps/pacientes/tests/test_api_permissions.py`

**Interfaces:**
- Consumes: `permissions.relacion_activa`, `permissions.es_principal`,
  `permissions.puede_registrar` (Task 2).
- Produces: `api_permissions.EsCuidadorDelPaciente` (DRF `BasePermission` subclass;
  `has_object_permission` returns true iff `relacion_activa(request.user, obj) is
  not None` or `obj.usuario_id == request.user.id`, where `obj` resolves to the
  relevant `Paciente` — views needing this define `get_paciente(obj)`-style access
  consistently in later tasks).
- Produces: `api_permissions.EsCuidadorPrincipal` — `has_object_permission` wraps
  `es_principal`.
- Produces: `api_permissions.PuedeRegistrar` — `has_object_permission` wraps
  `puede_registrar`.

- [ ] **Step 1: Write the failing tests**

```python
def test_es_cuidador_del_paciente_denies_unrelated_user(api_rf):
    request = api_rf.get("/")
    request.user = unrelated_user
    assert EsCuidadorDelPaciente().has_object_permission(request, view=None, obj=paciente) is False

def test_es_cuidador_principal_denies_secundario(api_rf):
    ...
def test_puede_registrar_denies_non_autonomous_patient(api_rf):
    ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/pacientes/tests/test_api_permissions.py -v`
Expected: FAIL

- [ ] **Step 3: Configure `REST_FRAMEWORK` in `base.py` and implement the three permission classes**

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/apps/pacientes/tests/test_api_permissions.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/config/settings/base.py backend/apps/pacientes/
git commit -m "feat: configure DRF session auth and object-level permission classes"
```

---

## Task 9: API — pacientes y cuidadores

**Files:**
- Create: `backend/apps/pacientes/serializers.py`
- Create: `backend/apps/pacientes/views_api.py`
- Create: `backend/apps/pacientes/urls_api.py`
- Modify: `backend/config/urls.py` (include `apps.pacientes.urls_api` under `/api/`)
- Test: `backend/apps/pacientes/tests/test_api_pacientes.py`

**Interfaces:**
- Consumes: `Paciente`, `RelacionCuidado`, `registrar_auditoria`, `LogAuditoria`
  (Tasks 2–3); `EsCuidadorPrincipal`, `EsCuidadorDelPaciente` (Task 8).
- Produces endpoints: `POST /api/pacientes/` (crea `Paciente` + `RelacionCuidado`
  principal for `request.user`), `POST /api/pacientes/<id>/cuidadores/` (crea
  `User` + `RelacionCuidado` secundario; principal only; calls
  `registrar_auditoria(..., accion=INVITAR_CUIDADOR)`), `PATCH
  /api/pacientes/<id>/autonomia/` (toggles `puede_autogestionarse`; principal only;
  audits `CAMBIAR_AUTONOMIA`), `PATCH /api/pacientes/<id>/archivar/` (sets
  `activo=False`; principal only; audits `ARCHIVAR_PACIENTE`), `PATCH
  /api/relaciones/<id>/revocar/` (sets `RelacionCuidado.activo=False`; principal
  only; audits `RETIRAR_CUIDADOR`), `GET /api/pacientes/<id>/` (any active
  cuidador or the patient themself).

- [ ] **Step 1: Write the failing tests**

```python
def test_secondary_caregiver_cannot_invite_another_caregiver(api_client):
    api_client.force_authenticate(secundario)
    resp = api_client.post(f"/api/pacientes/{paciente.id}/cuidadores/", {...})
    assert resp.status_code == 403

def test_cuidador_of_other_patient_cannot_read_this_patient(api_client):
    api_client.force_authenticate(cuidador_de_otro_paciente)
    resp = api_client.get(f"/api/pacientes/{paciente.id}/")
    assert resp.status_code in (403, 404)

def test_cambiar_autonomia_writes_audit_log(api_client):
    api_client.force_authenticate(principal)
    api_client.patch(f"/api/pacientes/{paciente.id}/autonomia/", {"puede_autogestionarse": True})
    assert LogAuditoria.objects.filter(paciente=paciente, accion="cambiar_autonomia").exists()

def test_revoking_access_keeps_past_registrotoma_and_nota_intact(api_client):
    # create history as secundario, revoke, assert history rows still exist
    # and the revoked user can no longer GET the patient
    ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/pacientes/tests/test_api_pacientes.py -v`
Expected: FAIL

- [ ] **Step 3: Implement serializers and `ModelViewSet`/`APIView`s per the endpoint list above**

Each mutating endpoint calls the matching `registrar_auditoria` right after the
model change, inside the same view method — not via a signal, so it stays easy to
point at in the defense.

- [ ] **Step 4: Wire `urls_api.py` and include it from `config/urls.py` under `/api/`**

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest backend/apps/pacientes/tests/test_api_pacientes.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/apps/pacientes/ backend/config/urls.py
git commit -m "feat: add pacientes/cuidadores API with audit logging"
```

---

## Task 10: API — medicación y horarios

**Files:**
- Create: `backend/apps/seguimiento/serializers.py` (Medicacion/Horario parts)
- Create: `backend/apps/seguimiento/views_api.py` (Medicacion/Horario parts)
- Create: `backend/apps/seguimiento/urls_api.py`
- Modify: `backend/config/urls.py` (include under `/api/`)
- Test: `backend/apps/seguimiento/tests/test_api_medicacion.py`

**Interfaces:**
- Consumes: `Medicacion`, `Horario` (Task 4); `EsCuidadorDelPaciente`,
  `EsCuidadorPrincipal` (Task 8).
- Produces: `GET/POST /api/pacientes/<id>/medicacion/`, `PATCH/DELETE
  /api/medicacion/<id>/` — principal only for create/update/delete (matches spec §5
  matrix row "CRUD medicación/horarios"); any active cuidador or the patient can
  `GET`. `Horario` nested under the same serializer (writable nested create).

- [ ] **Step 1: Write the failing tests**

```python
def test_secundario_cannot_create_medicacion(api_client):
    api_client.force_authenticate(secundario)
    resp = api_client.post(f"/api/pacientes/{paciente.id}/medicacion/", {...})
    assert resp.status_code == 403

def test_secundario_can_list_medicacion(api_client):
    api_client.force_authenticate(secundario)
    resp = api_client.get(f"/api/pacientes/{paciente.id}/medicacion/")
    assert resp.status_code == 200
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/seguimiento/tests/test_api_medicacion.py -v`
Expected: FAIL

- [ ] **Step 3: Implement serializers, views and URLs**

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/apps/seguimiento/tests/test_api_medicacion.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/seguimiento/
git commit -m "feat: add medicacion/horarios API"
```

---

## Task 11: API — registro de tomas

**Files:**
- Modify: `backend/apps/seguimiento/serializers.py` (add `RegistroToma` serializer)
- Modify: `backend/apps/seguimiento/views_api.py` (add registro view)
- Modify: `backend/apps/seguimiento/urls_api.py`
- Test: `backend/apps/seguimiento/tests/test_api_registro_toma.py`

**Interfaces:**
- Consumes: `services.registrar_toma` (Task 5); `PuedeRegistrar` (Task 8).
- Produces: `POST /api/horarios/<id>/registrar/` — body `{}` (no fields needed,
  `horario`, `fecha=today`, `usuario=request.user` are derived server-side). Calls
  `services.registrar_toma`; translates its `ValidationError` into HTTP 400; its
  permission denial into HTTP 403 via `PuedeRegistrar`.

- [ ] **Step 1: Write the failing tests**

```python
def test_non_autonomous_patient_cannot_register_own_toma(api_client):
    api_client.force_authenticate(paciente_no_autonomo.usuario)
    resp = api_client.post(f"/api/horarios/{horario.id}/registrar/")
    assert resp.status_code == 403

def test_autonomous_patient_can_register_own_toma(api_client):
    api_client.force_authenticate(paciente_autonomo.usuario)
    resp = api_client.post(f"/api/horarios/{horario.id}/registrar/")
    assert resp.status_code == 201

def test_duplicate_registration_same_day_returns_400(api_client):
    ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/seguimiento/tests/test_api_registro_toma.py -v`
Expected: FAIL

- [ ] **Step 3: Implement the view and URL**

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/apps/seguimiento/tests/test_api_registro_toma.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/seguimiento/
git commit -m "feat: add registro de tomas API"
```

---

## Task 12: API — notas

**Files:**
- Modify: `backend/apps/seguimiento/serializers.py` (add `Nota` serializer)
- Modify: `backend/apps/seguimiento/views_api.py` (add Nota views)
- Modify: `backend/apps/seguimiento/urls_api.py`
- Test: `backend/apps/seguimiento/tests/test_api_nota.py`

**Interfaces:**
- Consumes: `Nota` (Task 6); `PuedeRegistrar`, `EsCuidadorPrincipal` (Task 8).
- Produces: `GET/POST /api/pacientes/<id>/notas/` (create: any active cuidador, or
  the patient if autonomous — same rule as tomas, via `PuedeRegistrar`), `PATCH
  /api/notas/<id>/eliminar/` (soft delete, `eliminada=True`; principal only). No
  `PUT`/`PATCH` on the note's text anywhere.

- [ ] **Step 1: Write the failing tests**

```python
def test_nota_create_endpoint_has_no_update_route(api_client):
    api_client.force_authenticate(principal)
    resp = api_client.patch(f"/api/notas/{nota.id}/", {"texto": "cambiado"})
    assert resp.status_code == 404  # no such route at all

def test_secundario_cannot_soft_delete_nota(api_client):
    api_client.force_authenticate(secundario)
    resp = api_client.patch(f"/api/notas/{nota.id}/eliminar/")
    assert resp.status_code == 403

def test_non_autonomous_patient_cannot_create_nota(api_client):
    ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/seguimiento/tests/test_api_nota.py -v`
Expected: FAIL

- [ ] **Step 3: Implement serializer, views and URLs**

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/apps/seguimiento/tests/test_api_nota.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/seguimiento/
git commit -m "feat: add notas API with soft delete restricted to principal"
```

---

## Task 13: API — citas

**Files:**
- Modify: `backend/apps/seguimiento/serializers.py` (add `Cita` serializer)
- Modify: `backend/apps/seguimiento/views_api.py` (add `Cita` viewset)
- Modify: `backend/apps/seguimiento/urls_api.py`
- Test: `backend/apps/seguimiento/tests/test_api_cita.py`

**Interfaces:**
- Consumes: `Cita` (Task 7); `EsCuidadorDelPaciente` (Task 8).
- Produces: `GET/POST/PATCH/DELETE /api/pacientes/<id>/citas/` and
  `/api/citas/<id>/` — principal and secundario can CRUD (spec §5 matrix); the
  patient can only `GET`.

- [ ] **Step 1: Write the failing tests**

```python
def test_secundario_can_create_cita(api_client):
    api_client.force_authenticate(secundario)
    resp = api_client.post(f"/api/pacientes/{paciente.id}/citas/", {...})
    assert resp.status_code == 201

def test_patient_cannot_create_cita(api_client):
    api_client.force_authenticate(paciente_autonomo.usuario)
    resp = api_client.post(f"/api/pacientes/{paciente.id}/citas/", {...})
    assert resp.status_code == 403
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/seguimiento/tests/test_api_cita.py -v`
Expected: FAIL

- [ ] **Step 3: Implement serializer, viewset and URLs**

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/apps/seguimiento/tests/test_api_cita.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/seguimiento/
git commit -m "feat: add citas API"
```

---

## Task 14: API — historial de auditoría (solo lectura)

**Files:**
- Modify: `backend/apps/pacientes/serializers.py` (add `LogAuditoria` serializer)
- Modify: `backend/apps/pacientes/views_api.py` (add read-only view)
- Modify: `backend/apps/pacientes/urls_api.py`
- Test: `backend/apps/pacientes/tests/test_api_auditoria.py`

**Interfaces:**
- Consumes: `LogAuditoria` (Task 3); `EsCuidadorPrincipal` (Task 8).
- Produces: `GET /api/pacientes/<id>/auditoria/` — principal only, ordered newest
  first, read-only (no POST/PATCH/DELETE route exists for this resource at all).

- [ ] **Step 1: Write the failing tests**

```python
def test_secundario_cannot_read_audit_log(api_client):
    api_client.force_authenticate(secundario)
    resp = api_client.get(f"/api/pacientes/{paciente.id}/auditoria/")
    assert resp.status_code == 403

def test_audit_log_ordered_newest_first(api_client):
    ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/pacientes/tests/test_api_auditoria.py -v`
Expected: FAIL

- [ ] **Step 3: Implement the read-only view and URL**

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/apps/pacientes/tests/test_api_auditoria.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/pacientes/
git commit -m "feat: add read-only audit log API for cuidador principal"
```

---

## Task 15: API — panel del día (endpoint agregado para React)

**Files:**
- Create: `backend/apps/panel/__init__.py`
- Create: `backend/apps/panel/apps.py`
- Create: `backend/apps/panel/serializers.py`
- Create: `backend/apps/panel/views_api.py`
- Create: `backend/apps/panel/urls_api.py`
- Modify: `backend/config/urls.py` (include under `/api/`)
- Modify: `backend/config/settings/base.py` (add `apps.panel`)
- Test: `backend/apps/panel/tests/test_api_panel.py`

**Interfaces:**
- Consumes: `services.tomas_pendientes_hoy`, `services.adherencia_ultimos_7_dias`
  (Task 5); `Cita`, `Nota` (Tasks 6–7); `EsCuidadorDelPaciente` (Task 8).
- Produces: `GET /api/pacientes/<id>/panel/` returning `{"tomas_pendientes": [...],
  "adherencia_7_dias": float, "proxima_cita": {...} | null, "notas_recientes":
  [...]}`. `proxima_cita` is the earliest `Cita` with `fecha_hora` within the next 7
  days, else `null`. `notas_recientes` is the last 5 non-`eliminada` notes.

- [ ] **Step 1: Write the failing tests**

```python
def test_panel_includes_pending_tomas_and_adherence(api_client):
    api_client.force_authenticate(principal)
    resp = api_client.get(f"/api/pacientes/{paciente.id}/panel/")
    assert resp.status_code == 200
    assert "tomas_pendientes" in resp.data and "adherencia_7_dias" in resp.data

def test_panel_proxima_cita_null_when_none_within_7_days(api_client):
    ...

def test_panel_denies_unrelated_cuidador(api_client):
    ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/panel/tests/test_api_panel.py -v`
Expected: FAIL

- [ ] **Step 3: Implement the aggregate view, serializer and URL**

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/apps/panel/tests/test_api_panel.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/panel/ backend/config/
git commit -m "feat: add panel del dia aggregate API endpoint"
```

---

## Task 16: Django templates — autenticación, gestión de paciente/cuidadores/autonomía, historial

**Files:**
- Create: `backend/apps/pacientes/templates/pacientes/base.html`
- Create: `backend/apps/pacientes/templates/pacientes/login.html`
- Create: `backend/apps/pacientes/templates/pacientes/paciente_form.html`
- Create: `backend/apps/pacientes/templates/pacientes/cuidador_form.html`
- Create: `backend/apps/pacientes/templates/pacientes/autonomia.html`
- Create: `backend/apps/pacientes/templates/pacientes/auditoria.html`
- Modify: `backend/apps/pacientes/views.py` (create — template `View`s/`FormView`s)
- Modify: `backend/apps/pacientes/urls.py` (create — non-API URLs)
- Modify: `backend/config/urls.py` (include `apps.pacientes.urls`,
  `django.contrib.auth.urls` for login/logout)
- Test: `backend/apps/pacientes/tests/test_views.py`

**Interfaces:**
- Consumes: `Paciente`, `RelacionCuidado`, `registrar_auditoria`,
  `permissions.es_principal` (Tasks 2–3); Django's built-in
  `LoginView`/`LogoutView`.
- Produces: server-rendered forms calling the same model operations as the API
  views (Task 9) — these are the "formularios validados" the spec/guide require,
  independent of the React panel. Each form uses Django `ModelForm` with
  `clean_*` validation matching the service-layer rules.

- [ ] **Step 1: Write the failing tests**

```python
def test_login_required_redirects_anonymous_user(client):
    resp = client.get(reverse("pacientes:autonomia", args=[paciente.id]))
    assert resp.status_code == 302

def test_secundario_gets_403_on_autonomia_form(client):
    client.force_login(secundario)
    resp = client.post(reverse("pacientes:autonomia", args=[paciente.id]), {...})
    assert resp.status_code == 403
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/apps/pacientes/tests/test_views.py -v`
Expected: FAIL

- [ ] **Step 3: Implement the templates, forms, views and URLs**

Reuse the same permission helpers from Task 2/8 inside each view (e.g.
`UserPassesTestMixin` checking `es_principal`) — do not duplicate the permission
logic.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/apps/pacientes/tests/test_views.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/pacientes/ backend/config/urls.py
git commit -m "feat: add Django templates for patient/caregiver management"
```

---

## Task 17: Django templates — medicación, horarios, notas, citas

**Files:**
- Create: `backend/apps/seguimiento/templates/seguimiento/medicacion_form.html`
- Create: `backend/apps/seguimiento/templates/seguimiento/nota_form.html`
- Create: `backend/apps/seguimiento/templates/seguimiento/cita_form.html`
- Create: `backend/apps/seguimiento/templates/seguimiento/listas.html`
- Modify: `backend/apps/seguimiento/views.py` (create)
- Modify: `backend/apps/seguimiento/urls.py` (create — non-API URLs)
- Modify: `backend/config/urls.py` (include `apps.seguimiento.urls`)
- Test: `backend/apps/seguimiento/tests/test_views.py`

**Interfaces:**
- Consumes: `Medicacion`, `Horario`, `Nota`, `Cita` (Tasks 4, 6, 7);
  `permissions.es_cuidador`, `permissions.puede_registrar` (Task 2).

- [ ] **Step 1: Write the failing tests**

```python
def test_patient_without_autonomia_cannot_access_nota_form(client):
    client.force_login(paciente_no_autonomo.usuario)
    resp = client.get(reverse("seguimiento:nota_crear", args=[paciente.id]))
    assert resp.status_code == 403
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/apps/seguimiento/tests/test_views.py -v`
Expected: FAIL

- [ ] **Step 3: Implement templates, forms, views and URLs**

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest backend/apps/seguimiento/tests/test_views.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/seguimiento/ backend/config/urls.py
git commit -m "feat: add Django templates for medicacion/notas/citas"
```

---

## Task 18: Vista de informe exportable (HTML imprimible)

**Files:**
- Create: `backend/apps/panel/templates/panel/informe.html`
- Modify: `backend/apps/panel/views.py` (create — `InformeView`)
- Modify: `backend/apps/panel/urls.py` (create — non-API URL)
- Modify: `backend/config/urls.py` (include `apps.panel.urls`)
- Test: `backend/apps/panel/tests/test_informe.py`

**Interfaces:**
- Consumes: `Nota` (Task 6); the query pattern from
  `services.adherencia_ultimos_7_dias` (Task 5), generalized with a day-count
  parameter.
- Produces: `services.adherencia_ultimo_mes(paciente: Paciente) -> float` in
  `backend/apps/seguimiento/services.py` — same computation as
  `adherencia_ultimos_7_dias` but over the last 30 days.
- Produces: `GET /pacientes/<id>/informe/` — server-rendered HTML with a `@media
  print` stylesheet, showing the patient's name, the month's adherence percentage,
  and non-deleted notes from the last 30 days. Accessible to any active cuidador or
  the patient.

- [ ] **Step 1: Write the failing test**

```python
def test_informe_shows_monthly_adherence_and_notes(client):
    client.force_login(principal)
    resp = client.get(reverse("panel:informe", args=[paciente.id]))
    assert resp.status_code == 200
    assert b"%" in resp.content
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/apps/panel/tests/test_informe.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `services.adherencia_ultimo_mes`, the view and the printable template**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/apps/panel/tests/test_informe.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/panel/ backend/apps/seguimiento/services.py backend/config/urls.py
git commit -m "feat: add printable informe view"
```

---

## Task 19: Frontend React scaffolding and Django static integration

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/vite.config.js`
- Create: `frontend/index.html`
- Create: `frontend/src/main.jsx`
- Create: `frontend/src/api.js`
- Modify: `backend/config/settings/base.py` (`STATICFILES_DIRS` includes
  `frontend/dist`; whitenoise middleware)
- Create: `backend/apps/panel/templates/panel/index.html` (loads the Vite build's
  hashed JS/CSS entrypoints)

**Interfaces:**
- Produces: `frontend/src/api.js` exports `getPanel(pacienteId) -> Promise<object>`
  and `registrarToma(horarioId) -> Promise<Response>`, both reading the CSRF token
  from the `csrftoken` cookie and sending it as `X-CSRFToken`, both using
  `credentials: "include"` so the Django session cookie is sent.

- [ ] **Step 1: Scaffold the Vite React app**

`npm create vite@latest frontend -- --template react`, strip the demo content from
`App.jsx`/`main.jsx` down to a placeholder `<div id="panel-root" />` mount point.

- [ ] **Step 2: Implement `frontend/src/api.js`**

```js
export function getCsrfToken() {
  return document.cookie.split("; ").find(r => r.startsWith("csrftoken="))?.split("=")[1];
}
export async function getPanel(pacienteId) { /* fetch GET /api/pacientes/{id}/panel/ */ }
export async function registrarToma(horarioId) { /* fetch POST /api/horarios/{id}/registrar/ with X-CSRFToken */ }
```

- [ ] **Step 3: Wire the Django static settings and the `panel/index.html` template that mounts the bundle**

- [ ] **Step 4: Verify manually**

Run: `cd frontend && npm run build`, then `python manage.py collectstatic
--noinput` and load `/panel/<id>/` in a browser — confirm no console errors and the
bundle loads.

- [ ] **Step 5: Commit**

```bash
git add frontend/ backend/config/settings/base.py backend/apps/panel/templates/
git commit -m "chore: scaffold React panel app and wire it into Django static files"
```

---

## Task 20: Frontend — componente Panel del día

**Files:**
- Create: `frontend/src/Panel.jsx`
- Create: `frontend/src/Panel.css`
- Modify: `frontend/src/main.jsx` (render `<Panel pacienteId={...} />` reading the
  id from the mount div's `data-paciente-id` attribute)
- Create: `frontend/src/Panel.test.jsx`
- Create: `frontend/vitest.config.js`

**Interfaces:**
- Consumes: `api.getPanel`, `api.registrarToma` (Task 19); the JSON shape from
  `GET /api/pacientes/<id>/panel/` (Task 15).
- Produces: `Panel({ pacienteId })` React component rendering the four panel
  sections (tomas pendientes, adherencia 7 días, próxima cita, notas recientes),
  with a button per pending toma that calls `registrarToma` and removes it from the
  list on success.

- [ ] **Step 1: Write the failing test**

```jsx
// Panel.test.jsx
test("renders pending tomas returned by the API", async () => {
  vi.spyOn(api, "getPanel").mockResolvedValue({ tomas_pendientes: [{horario_id: 1, farmaco: "Metformina", hora: "08:00"}], adherencia_7_dias: 80, proxima_cita: null, notas_recientes: [] });
  render(<Panel pacienteId={1} />);
  expect(await screen.findByText(/Metformina/)).toBeInTheDocument();
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run Panel.test.jsx`
Expected: FAIL

- [ ] **Step 3: Implement `Panel.jsx`**

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run Panel.test.jsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/
git commit -m "feat: add Panel del dia React component"
```

---

## Task 21: Datos semilla, README y configuración de producción

**Files:**
- Create: `backend/apps/pacientes/management/commands/seed_demo.py`
- Create: `README.md`
- Modify: `backend/config/settings/prod.py` (`SECURE_SSL_REDIRECT`,
  `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `ALLOWED_HOSTS` from env)
- Test: `backend/apps/pacientes/tests/test_seed_demo.py`

**Interfaces:**
- Produces: `python manage.py seed_demo` creates at least one autonomous and one
  non-autonomous `Paciente`, each with a principal and a secondary caregiver
  account, realistic `Medicacion`/`Horario`, a week of `RegistroToma` history,
  a few `Nota`, and one upcoming `Cita` — satisfying the guide's "usuarios de
  prueba por rol" requirement. Prints the created test credentials to stdout.

- [ ] **Step 1: Write the failing test**

```python
def test_seed_demo_creates_both_autonomy_variants():
    call_command("seed_demo")
    assert Paciente.objects.filter(puede_autogestionarse=True).exists()
    assert Paciente.objects.filter(puede_autogestionarse=False).exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/apps/pacientes/tests/test_seed_demo.py -v`
Expected: FAIL

- [ ] **Step 3: Implement the management command**

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/apps/pacientes/tests/test_seed_demo.py -v`
Expected: PASS

- [ ] **Step 5: Write `README.md`**

Cover: instalación local (venv, `requirements.txt`, `.env` desde `.env.example`,
`npm install` en `frontend/`), cómo correr migraciones y `seed_demo`, cómo correr
los tests (`pytest`), variables de entorno requeridas, y la URL pública (placeholder
hasta el Task 22).

- [ ] **Step 6: Harden `prod.py` per the Global Constraints security settings**

- [ ] **Step 7: Commit**

```bash
git add backend/apps/pacientes/management/ backend/config/settings/prod.py README.md
git commit -m "feat: add demo seed data, README and production security settings"
```

---

## Task 22: Despliegue manual en Render (checklist, sin TDD)

No code changes — an operational checklist, since "the deploy succeeded" isn't
something a unit test can assert.

- [ ] Create a Render Web Service from the GitHub repo (`backend/` as root), build
  command installs `requirements.txt` and runs `npm --prefix ../frontend install &&
  npm --prefix ../frontend run build` before `collectstatic`.
- [ ] Create a Render managed PostgreSQL instance; set `DATABASE_URL` on the web
  service from it.
- [ ] Set `DJANGO_ENV=prod`, `SECRET_KEY`, `ALLOWED_HOSTS` as Render environment
  variables — never committed.
- [ ] Run `python manage.py migrate` and `python manage.py seed_demo` via Render's
  one-off job/shell.
- [ ] Visit the public URL over HTTPS, log in with each seeded role, confirm the
  `/panel/<id>/` React view loads data from the API.
- [ ] Run `pip-audit` against `requirements.txt` and record the result (clean, or
  the justification for any flagged dependency) in `README.md`, per spec §7.
- [ ] Confirm Render's managed Postgres automatic backups are enabled for the
  instance — this is the project's backup strategy (spec §7, §9); no custom
  backup tooling is built.
- [ ] Record the public URL and seeded test credentials in `README.md` and in the
  Academia submission comment field, per the guide's requirement.
