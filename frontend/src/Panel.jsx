import { useEffect, useState } from "react";
import "./Panel.css";
import { getPanel, registrarToma } from "./api.js";

// Renders the four sections of GET /api/pacientes/<id>/panel/
// (apps.panel.views_api.PanelDiaView): tomas pendientes (with a
// register button per row), adherencia_7_dias, proxima_cita and
// notas_recientes. The only write action is registering a pending toma,
// which optimistically removes it from the list on success and leaves
// it in place with an inline error message on failure.

function formatFechaHora(fechaHora) {
  const parsed = new Date(fechaHora);
  if (Number.isNaN(parsed.getTime())) {
    return fechaHora;
  }
  return parsed.toLocaleString();
}

export default function Panel({ pacienteId }) {
  const [panel, setPanel] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [tomaErrors, setTomaErrors] = useState({});

  useEffect(() => {
    let cancelled = false;
    setPanel(null);
    setLoadError(null);
    setTomaErrors({});

    getPanel(pacienteId)
      .then((data) => {
        if (!cancelled) {
          setPanel(data);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setLoadError("No se pudo cargar el panel del dia. Intentalo de nuevo.");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [pacienteId]);

  async function handleRegistrar(horarioId) {
    setTomaErrors((prev) => {
      if (!(horarioId in prev)) return prev;
      const next = { ...prev };
      delete next[horarioId];
      return next;
    });

    try {
      const response = await registrarToma(horarioId);
      if (!response.ok) {
        throw new Error(`registrarToma failed: ${response.status}`);
      }
      setPanel((prev) => ({
        ...prev,
        tomas_pendientes: prev.tomas_pendientes.filter(
          (toma) => toma.horario_id !== horarioId,
        ),
      }));
    } catch {
      setTomaErrors((prev) => ({
        ...prev,
        [horarioId]: "No se pudo registrar la toma. Intentalo de nuevo.",
      }));
    }
  }

  if (loadError) {
    return <p className="panel-error">{loadError}</p>;
  }

  if (!panel) {
    return <p>Cargando panel del dia...</p>;
  }

  return (
    <div className="panel">
      <section aria-labelledby="tomas-pendientes-heading">
        <h2 id="tomas-pendientes-heading">Tomas pendientes</h2>
        {panel.tomas_pendientes.length === 0 ? (
          <p>Sin tomas pendientes.</p>
        ) : (
          <ul>
            {panel.tomas_pendientes.map((toma) => (
              <li key={toma.horario_id}>
                <div>
                  <span>
                    {toma.hora} - {toma.farmaco}
                  </span>
                  {tomaErrors[toma.horario_id] && (
                    <p className="toma-error">{tomaErrors[toma.horario_id]}</p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => handleRegistrar(toma.horario_id)}
                >
                  Registrar
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="adherencia-heading">
        <h2 id="adherencia-heading">Adherencia (ultimos 7 dias)</h2>
        <p className="adherencia-valor">{panel.adherencia_7_dias}%</p>
      </section>

      <section aria-labelledby="proxima-cita-heading">
        <h2 id="proxima-cita-heading">Proxima cita</h2>
        {panel.proxima_cita ? (
          <p>
            {panel.proxima_cita.motivo} - {formatFechaHora(panel.proxima_cita.fecha_hora)}
            {panel.proxima_cita.lugar ? ` - ${panel.proxima_cita.lugar}` : ""}
          </p>
        ) : (
          <p>Ninguna.</p>
        )}
      </section>

      <section aria-labelledby="notas-recientes-heading">
        <h2 id="notas-recientes-heading">Notas recientes</h2>
        {panel.notas_recientes.length === 0 ? (
          <p>Sin notas recientes.</p>
        ) : (
          <ul>
            {panel.notas_recientes.map((nota) => (
              <li key={nota.id}>{nota.texto}</li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
