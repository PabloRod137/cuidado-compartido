// Envoltorio sencillo sobre fetch para la vista React del panel. Habla
// con los endpoints de DRF que ya existen (apps.panel / apps.seguimiento)
// usando la misma autenticación por cookie de sesión que usan las
// páginas renderizadas por Django -- en este proyecto no hay un sistema
// aparte de tokens/JWT (ver backend/config/settings/base.py).

// Django manda el token CSRF como cookie legible por JS (no es
// httpOnly), así que lo sacamos de document.cookie en vez de pedirlo
// por una llamada aparte. Hay que mandarlo de vuelta en cada POST en
// la cabecera X-CSRFToken o Django lo rechaza con un 403.
export function getCsrfToken() {
  return document.cookie
    .split("; ")
    .find((row) => row.startsWith("csrftoken="))
    ?.split("=")[1];
}

// GET /api/pacientes/<pacienteId>/panel/ (apps.panel.views_api.PanelDiaView)
export async function getPanel(pacienteId) {
  const response = await fetch(`/api/pacientes/${pacienteId}/panel/`, {
    method: "GET",
    credentials: "include",
    headers: {
      Accept: "application/json",
    },
  });
  if (!response.ok) {
    throw new Error(`getPanel failed: ${response.status}`);
  }
  return response.json();
}

// POST /api/horarios/<horarioId>/registrar/
// (apps.seguimiento.views_api, name="horario-registrar-toma")
//
// A propósito NO comprobamos response.ok aquí ni lanzamos un error: esa
// decisión se la dejamos a quien llame (Panel.jsx), porque un 400 (p.
// ej. "ya se había registrado esta toma hoy") no es lo mismo que un
// fallo de red, y el componente quiere poder distinguirlos y mostrar
// cada caso de forma distinta.
export async function registrarToma(horarioId) {
  return fetch(`/api/horarios/${horarioId}/registrar/`, {
    method: "POST",
    credentials: "include",
    headers: {
      "X-CSRFToken": getCsrfToken(),
    },
  });
}

// DELETE /api/horarios/<horarioId>/registrar/ -- deshace la toma de hoy
// que tú mismo registraste (mismo recurso que registrarToma, otro
// método). Mismo criterio que registrarToma: no comprobamos
// response.ok aquí, eso lo decide quien llame.
export async function undoRegistrarToma(horarioId) {
  return fetch(`/api/horarios/${horarioId}/registrar/`, {
    method: "DELETE",
    credentials: "include",
    headers: {
      "X-CSRFToken": getCsrfToken(),
    },
  });
}
