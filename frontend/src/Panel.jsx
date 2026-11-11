import { useEffect, useState } from "react";
import "./Panel.css";
import { getPanel, registrarToma, undoRegistrarToma } from "./api.js";

// Pinta las cuatro secciones de GET /api/pacientes/<id>/panel/
// (apps.panel.views_api.PanelDiaView): tomas pendientes (con un botón
// de registrar por fila), adherencia_7_dias, proxima_cita y
// notas_recientes. La única acción que escribe algo es registrar una
// toma pendiente, que quita la fila de la lista al instante si sale
// bien y la deja puesta con un mensaje de error si falla.

// `fecha_hora` llega como string ISO desde el backend. new Date() de un
// string raro devuelve un "Invalid Date" en vez de lanzar un error, así
// que comprobamos getTime() a mano y, si no es una fecha válida,
// enseñamos el string tal cual en vez de "Invalid Date" en pantalla.
function formatFechaHora(fechaHora) {
  const parsed = new Date(fechaHora);
  if (Number.isNaN(parsed.getTime())) {
    return fechaHora;
  }
  return parsed.toLocaleString();
}

function TomasPendientes({ tomas, tomaErrors, onRegistrar }) {
  return (
    <section aria-labelledby="tomas-pendientes-heading">
      <h2 id="tomas-pendientes-heading">Tomas pendientes</h2>
      {tomas.length === 0 ? (
        <p>Sin tomas pendientes.</p>
      ) : (
        <ul>
          {tomas.map((toma) => (
            <li key={toma.horario_id}>
              <div>
                <span>
                  {toma.hora} - {toma.farmaco}
                </span>
                {tomaErrors[toma.horario_id] && (
                  <p className="toma-error">{tomaErrors[toma.horario_id]}</p>
                )}
              </div>
              <button type="button" onClick={() => onRegistrar(toma.horario_id)}>
                Registrar
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

const TENDENCIA_TEXTO = {
  mejor: "↑ mejor que la semana pasada",
  peor: "↓ peor que la semana pasada",
  igual: "→ igual que la semana pasada",
};

function Adherencia({ valor, tendencia }) {
  return (
    <section aria-labelledby="adherencia-heading">
      <h2 id="adherencia-heading">Adherencia (ultimos 7 dias)</h2>
      <p className="adherencia-valor">{valor}%</p>
      <p className="adherencia-tendencia">{TENDENCIA_TEXTO[tendencia] ?? tendencia}</p>
    </section>
  );
}

function ProximasCitas({ citas }) {
  return (
    <section aria-labelledby="proxima-cita-heading">
      <h2 id="proxima-cita-heading">Proximas citas</h2>
      {citas.length === 0 ? (
        <p>Ninguna.</p>
      ) : (
        <ul>
          {citas.map((cita) => (
            <li key={cita.id}>
              {cita.motivo} - {formatFechaHora(cita.fecha_hora)}
              {cita.lugar ? ` - ${cita.lugar}` : ""}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function NotasRecientes({ notas }) {
  return (
    <section aria-labelledby="notas-recientes-heading">
      <h2 id="notas-recientes-heading">Notas recientes</h2>
      {notas.length === 0 ? (
        <p>Sin notas recientes.</p>
      ) : (
        <ul>
          {notas.map((nota) => (
            <li key={nota.id}>{nota.texto}</li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function Panel({ pacienteId }) {
  const [panel, setPanel] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [tomaErrors, setTomaErrors] = useState({});
  const [ultimaRegistrada, setUltimaRegistrada] = useState(null);
  const [undoError, setUndoError] = useState(null);

  useEffect(() => {
    // `cancelled` evita el típico warning de React "no actualices el
    // estado de un componente que ya se ha desmontado": si el usuario
    // navega fuera del panel antes de que responda el fetch, el cleanup
    // de abajo lo pone a true y el .then/.catch ya no tocan el estado.
    let cancelled = false;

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
    // Si ya había un error de un intento anterior para esta misma toma,
    // lo limpiamos antes de reintentar -- así, si vuelve a fallar, el
    // usuario ve el mensaje nuevo y no uno viejo que ya no aplica.
    setTomaErrors((prev) => {
      if (!(horarioId in prev)) return prev;
      const next = { ...prev };
      delete next[horarioId];
      return next;
    });

    try {
      // api.registrarToma() no lanza error por un 4xx/5xx a propósito
      // (fetch solo rechaza la promesa por fallos de red), así que aquí
      // es donde comprobamos response.ok y decidimos que fue un fallo.
      const response = await registrarToma(horarioId);
      if (!response.ok) {
        throw new Error(`registrarToma failed: ${response.status}`);
      }
      // Actualización optimista: quitamos la toma de la lista en vez de
      // volver a pedir todo el panel. Es una sola toma, el servidor ya
      // confirmó que se guardó bien, y así la pantalla responde al
      // instante sin un segundo viaje de red.
      const toma = panel.tomas_pendientes.find((t) => t.horario_id === horarioId);
      setPanel((prev) => ({
        ...prev,
        tomas_pendientes: prev.tomas_pendientes.filter(
          (t) => t.horario_id !== horarioId,
        ),
      }));
      // Solo se puede deshacer la última toma registrada (ver el
      // backend, RegistrarTomaView.delete): guardar aquí una sola
      // "última registrada" refleja esa misma regla en el cliente.
      setUndoError(null);
      setUltimaRegistrada(toma);
    } catch {
      setTomaErrors((prev) => ({
        ...prev,
        [horarioId]: "No se pudo registrar la toma. Intentalo de nuevo.",
      }));
    }
  }

  async function handleDeshacer() {
    if (!ultimaRegistrada) return;
    try {
      const response = await undoRegistrarToma(ultimaRegistrada.horario_id);
      if (!response.ok) {
        throw new Error(`undoRegistrarToma failed: ${response.status}`);
      }
      setPanel((prev) => ({
        ...prev,
        tomas_pendientes: [...prev.tomas_pendientes, ultimaRegistrada],
      }));
      setUltimaRegistrada(null);
    } catch {
      setUndoError("No se pudo deshacer la toma. Intentalo de nuevo.");
    }
  }

  if (loadError) {
    return <p className="panel-error">{loadError}</p>;
  }

  if (!panel) {
    return (
      <div className="panel">
        <div className="skeleton-line" />
        <div className="skeleton-line" />
        <div className="skeleton-line" />
      </div>
    );
  }

  return (
    <div className="panel">
      <TomasPendientes
        tomas={panel.tomas_pendientes}
        tomaErrors={tomaErrors}
        onRegistrar={handleRegistrar}
      />
      {ultimaRegistrada && (
        <p className="deshacer-toma">
          <button type="button" onClick={handleDeshacer}>
            Deshacer
          </button>
          {undoError && <span className="toma-error"> {undoError}</span>}
        </p>
      )}
      <Adherencia valor={panel.adherencia_7_dias} tendencia={panel.adherencia_tendencia} />
      <ProximasCitas citas={panel.proximas_citas} />
      <NotasRecientes notas={panel.notas_recientes} />
    </div>
  );
}
