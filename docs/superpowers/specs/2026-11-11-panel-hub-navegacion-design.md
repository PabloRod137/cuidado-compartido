# Cuidado Compartido — Spec de diseño: el Panel como hub, navegación clara y funciones nuevas

Fecha: 2026-11-11.
Contexto: auditoría de la aplicación ya entregada (Fase 14), a petición del alumno, antes de la defensa.

## 1. Problema que resuelve

Con la aplicación ya funcional y probada en el navegador, se detectó en auditoría que
la navegación entre las pantallas de un mismo paciente es una colección de islas:

- Ninguna pantalla por-paciente (Panel, Listas, Cuidadores, Autonomía, Auditoría,
  Informe, los formularios de alta) tiene un enlace de vuelta a ninguna otra. La
  única salida es la barra global ("Mis pacientes"), perdiendo el contexto del
  paciente concreto.
- Cuidadores/Autonomía/Auditoría se enlazan entre sí, pero no con Listas/Panel/Informe.
- El nombre del botón de menú no coincide con el título real de la página
  (el menú dice "Auditoría", el `<h1>` dice "Historial"; el menú dice "Listas", el
  `<h1>` dice "Seguimiento").
- El Panel (la única vista de React) solo muestra "hoy": tomas pendientes, adherencia
  de 7 días, próxima cita, notas recientes. No hay ningún sitio donde ver los datos
  básicos del paciente (edad, condiciones crónicas) una vez creado, ni forma de
  archivarlo desde la interfaz aunque el modelo ya lo soporta.

A esto se añade una ronda de funciones pedidas explícitamente poniéndose en la piel
de un cuidador real, y un pase de modernización visual sobre los estilos ya
existentes (paleta, iconos, animaciones de la Fase 14).

## 2. Alcance

**Dentro de esta ronda:**
1. El Panel pasa a ser el hub de cada paciente (plantilla Django alrededor del
   widget de React existente, que no se toca en su lógica de datos).
2. Renombrado y fusión de pantallas: Listas → "Seguimiento clínico", Auditoría →
   "Historial de cambios", Informe → "Informe para el médico", Cuidadores +
   Autonomía → una sola pantalla "Cuidadores y permisos".
3. Enlace de vuelta ("← Volver al panel de {nombre}") en todas las pantallas y
   formularios por-paciente.
4. Ficha del paciente visible en el hub (nombre, edad, condiciones crónicas, estado,
   tu rol).
5. Archivar/reactivar un paciente desde la interfaz (solo principal).
6. Nota rápida desde el propio hub.
7. Varias citas próximas (no solo la siguiente) en el panel de React.
8. Aviso de tendencia de adherencia (esta semana vs. la anterior) en el panel de React.
9. Deshacer una toma: solo la última que tú mismo registraste, y solo el mismo día.
10. Buscar/filtrar notas por rango de fechas en Seguimiento clínico.
11. Ascender un cuidador secundario a principal, desde "Cuidadores y permisos".
12. Modernización visual: tarjetas en vez de tabla en "Mis pacientes", estado de
    carga tipo esqueleto en el panel de React, iconos nuevos (calendario, grupo,
    historial, documento) para la fila de navegación del hub.

**Fuera de alcance (igual que en el spec original, sigue aplicando):**
- Notificaciones push/email.
- PDF generado en servidor (el informe sigue siendo HTML imprimible).
- Convertir el panel de React en una SPA con router que cargue también
  listas/cuidadores/auditoría — se descarta explícitamente: multiplicaría el
  código JS y las llamadas de escritura a la API sin necesidad, alejándose de
  "backend Django + una vista en React" que es la arquitectura ya defendida.

## 3. Navegación: antes → después

| Antes (menú) | Antes (`<h1>`) | Después (menú y `<h1>` iguales) | Ruta |
|---|---|---|---|
| Panel | Panel del dia | Panel (sin cambio, pasa a ser el hub) | `panel:panel-app` |
| Listas | Seguimiento de X | Seguimiento clínico | `seguimiento:listas` (sin cambio de URL) |
| Auditoría | Historial de X | Historial de cambios | `pacientes:auditoria` (sin cambio de URL) |
| Informe | Informe de X | Informe para el médico | `panel:informe` (sin cambio de URL) |
| Cuidadores / Autonomía (2 pantallas) | Cuidadores de X / Autonomía de X | Cuidadores y permisos (1 pantalla) | nueva plantilla que incluye las dos existentes |

Solo cambian etiquetas visibles y una plantilla nueva que compone dos vistas ya
existentes — **no se renombra ningún `name=` de URL**, así que no hay riesgo de
romper un enlace existente en otra plantilla o en los tests.

"Cuidadores y permisos": una única plantilla con dos bloques, cada uno con su propio
`<form>` apuntando a la URL que ya existe hoy (`cuidador-create`,
`autonomia`, `relacion-revocar`) — no se tocan `CuidadoresListView` ni
`AutonomiaUpdateView`, solo se renderizan desde la misma plantilla. La URL
`pacientes:cuidadores` pasa a incluir también el contexto de `AutonomiaUpdateView`
(se fusionan los `get_context_data`); la URL `pacientes:autonomia` sigue existiendo
tal cual, para que el `POST` del formulario de autonomía no cambie.

El enlace de vuelta se implementa como un único include de plantilla
(`pacientes/_volver_panel.html`), parametrizado con `paciente`, insertado al
principio del `{% block content %}` de cada plantilla por-paciente. Ningún view
nuevo para esto: todas las vistas afectadas ya tienen `paciente` en su contexto.

## 4. Modelo de datos

Sin cambios de esquema salvo:
- `LogAuditoria.Accion` gana un valor nuevo: `ASCENDER_CUIDADOR` (migración
  trivial, solo amplía las choices del `CharField`).

Todo lo demás (ficha del paciente, archivar, próximas citas, tendencia de
adherencia, deshacer toma, filtro de notas) se apoya en campos que ya existen
(`Paciente.activo`, `Paciente.condiciones_cronicas`, `Cita.fecha_hora`,
`RegistroToma.registrado_por`/`fecha`).

## 5. Funcionalidades nuevas, una a una

**5.1 Archivar / reactivar paciente (plantilla nueva)**
- Vista nueva `PacienteArchivarToggleView` (solo principal, mismo mixin que ya usan
  `AuditoriaListView`/`CuidadoresListView`), con una pantalla de confirmación antes
  de aplicar el cambio (no un botón de un solo clic: es una acción con consecuencias
  — un paciente archivado deja de aparecer como activo, aunque su historial se
  conserva intacto).
- Reutiliza `Paciente.activo` y registra en auditoría con la acción ya existente
  `ARCHIVAR_PACIENTE` (ya está en el modelo, solo le faltaba una pantalla).
- Reactivar es la misma vista, el mismo botón, según el estado actual.

**5.2 Nota rápida desde el hub**
- Un `<form>` pequeño en la plantilla del Panel que apunta al `nota_crear` ya
  existente. Tras guardar, redirige de vuelta al propio Panel (no a Seguimiento
  clínico) — cambio de un parámetro `next` o de la URL de redirección en
  `NotaCreateView.form_valid`, condicionado a un parámetro de origen.

**5.3 Varias citas próximas**
- `PanelDiaView`/`PanelDiaSerializer`: `proxima_cita` (un objeto o `null`) pasa a
  `proximas_citas` (una lista de hasta 3, mismo filtro de ventana de 7 días que ya
  existe, con `[:3]` en vez de `.first()`).
- `Panel.jsx`: la sección "Próxima cita" pasa a listar hasta 3 líneas en vez de una.
- Cambio de forma de la API: se actualiza el único consumidor (`Panel.jsx`) y sus
  tests (`Panel.test.jsx`), más `test_api_panel.py`.

**5.4 Tendencia de adherencia**
- Nueva función en `services.py`: compara `_adherencia_en_periodo` de los últimos 7
  días contra los 7 días anteriores a esos (días 8-14), devuelve una de
  `"mejor"` / `"igual"` / `"peor"` con un margen de ±5 puntos para "igual" (evita
  que un redondeo de 0.1 marque "peor" sin motivo real).
- Se añade `adherencia_tendencia` al `PanelDiaSerializer` y se pinta en
  `Panel.jsx` como una flecha/etiqueta junto al porcentaje ya existente.

**5.5 Deshacer una toma**
- Regla acordada: se puede deshacer únicamente la **última** `RegistroToma` que
  **tú mismo** registraste, y solo si su `fecha` es **hoy**. Nunca una toma de un
  día anterior, ni una registrada por otro cuidador — mismo espíritu que la
  inmutabilidad de `Nota`, pero con una ventana de corrección inmediata para
  errores de un toque.
- Nuevo endpoint `DELETE /api/horarios/<id>/registrar/` (mismo recurso que el
  `POST` ya existente) y su vista de plantilla equivalente, ambos comprobando
  `registro.registrado_por == request.user` y `registro.fecha == timezone.localdate()`
  antes de borrar. Vuelve a aparecer en "tomas pendientes" al momento.
- `Panel.jsx`: un botón "Deshacer" junto a la toma que acabas de registrar,
  visible solo mientras esa toma sigue siendo "la última tuya de hoy".

**5.6 Filtro de notas por fecha**
- `SeguimientoListasView` (y `NotaListCreateView` en la API) aceptan `desde`/`hasta`
  por querystring, filtrando `Nota.creado_en` — valor por defecto: sin filtro,
  igual que hoy. Un `<form method="get">` sencillo con dos campos de fecha en
  Seguimiento clínico.

**5.7 Ascender cuidador a principal**
- Botón nuevo en "Cuidadores y permisos", junto a cada secundario, solo visible
  para el principal. Llama a una vista nueva `CuidadorAscenderView` (POST-only,
  mismo patrón que `CuidadorRevocarView`), que pone `rol=PRINCIPAL` en esa
  `RelacionCuidado` y registra `ASCENDER_CUIDADOR` en el log.
- No hay límite de principales simultáneos (ya era así desde el diseño original:
  "a propósito NO hay restricción de un solo principal por paciente").

## 6. Matriz de permisos — filas nuevas

| Acción | Principal | Secundario | Paciente autónomo | Paciente no autónomo |
|---|---|---|---|---|
| Archivar/reactivar paciente | Sí | No | No | No |
| Ascender cuidador a principal | Sí | No | No | No |
| Deshacer una toma | Solo la suya, de hoy | Solo la suya, de hoy | Solo la suya, de hoy | No |
| Filtrar notas por fecha | Sí (lectura) | Sí (lectura) | Sí (lectura, lo suyo) | Sí (lectura, lo suyo) |

Todas las comprobaciones nuevas reutilizan las funciones ya existentes de
`permissions.py` (`es_principal`, `puede_registrar`) — "deshacer toma" añade,
además, la comprobación de propiedad (`registrado_por == request.user`) y de
fecha, que no existía porque hasta ahora no había ningún endpoint de borrado ahí.

## 7. Arquitectura

Se mantiene íntegra la arquitectura descrita en el spec original (Django 5.2 + DRF,
React/Vite como única vista, sesión + CSRF, Argon2, `on_delete=PROTECT`). Los únicos
añadidos:
- Una plantilla nueva (`pacientes/cuidadores_permisos.html` o similar) que compone
  dos vistas existentes.
- Un include de plantilla reutilizable para el enlace de vuelta.
- Dos endpoints nuevos pequeños (archivar/reactivar, ascender cuidador) y un
  `DELETE` sobre un endpoint ya existente (deshacer toma).
- `PanelDiaSerializer`/`Panel.jsx` crecen en dos campos (`proximas_citas`,
  `adherencia_tendencia`), sin cambiar su contrato de autenticación/permisos.

## 8. Modernización visual

- "Mis pacientes": de tabla a tarjetas (una por paciente), reutilizando las clases
  `.card`/`.pill` ya existentes — cambio solo de plantilla y CSS, sin lógica nueva.
- Panel de React: estado de carga tipo esqueleto (placeholders grises animados)
  mientras llega el `fetch`, sustituyendo el texto plano "Cargando panel del
  día...".
- `templatetags/icons.py` gana 4 iconos nuevos (calendario, grupo, historial,
  documento) para la fila de navegación del hub, dibujados a mano con el mismo
  estilo que los 5 ya existentes — ninguna librería externa nueva.

## 9. Testing

- Cada endpoint/vista nuevo (archivar, ascender cuidador, deshacer toma, filtro de
  notas) lleva sus tests de permisos y de comportamiento, siguiendo el patrón ya
  establecido (`test_api_*.py`, `test_views.py`) — en particular: un secundario no
  puede archivar ni ascender a nadie; nadie puede deshacer una toma de otro usuario
  o de un día anterior.
- `services.py`: tests de `adherencia_tendencia` con los tres casos (mejor/igual/peor)
  y el caso borde de "sin datos en el periodo anterior".
- `Panel.jsx`: se amplía `Panel.test.jsx` para `proximas_citas` (lista, no un único
  objeto), `adherencia_tendencia` y el botón "Deshacer".
- La suite completa (262 backend + 9 frontend a día de hoy) tiene que seguir en
  verde antes de dar cualquier tarea por cerrada.

## 10. Limitaciones conscientes (para la memoria)

- "Deshacer toma" se limita deliberadamente a "la tuya, de hoy" — no es un
  historial de versiones de `RegistroToma`, es una corrección rápida de un error
  de un toque. Deshacer una toma de otro cuidador o de un día anterior seguiría
  requiriendo contactar al principal, igual que hoy.
- No hay límite de cuidadores principales por paciente (decisión ya tomada en el
  spec original); "ascender" solo añade una forma de llegar a ese estado desde la
  interfaz, antes solo alcanzable editando el admin de Django a mano.
- Se mantiene la decisión de no convertir el panel de React en una SPA — ver
  sección 2, "fuera de alcance".
