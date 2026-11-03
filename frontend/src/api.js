// Thin fetch wrapper for the panel React view. Talks to the existing DRF
// endpoints (apps.panel / apps.seguimiento) over the same session-cookie
// auth the server-rendered pages use -- there is no separate token/JWT
// auth in this project (see backend/config/settings/base.py).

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
export async function registrarToma(horarioId) {
  return fetch(`/api/horarios/${horarioId}/registrar/`, {
    method: "POST",
    credentials: "include",
    headers: {
      "X-CSRFToken": getCsrfToken(),
    },
  });
}
