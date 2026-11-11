import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";
import Panel from "./Panel.jsx";
import * as api from "./api.js";

afterEach(() => {
  vi.restoreAllMocks();
});

function basePanel(overrides = {}) {
  return {
    tomas_pendientes: [],
    adherencia_7_dias: 0,
    adherencia_tendencia: "igual",
    proximas_citas: [],
    notas_recientes: [],
    ...overrides,
  };
}

test("renders pending tomas returned by the API", async () => {
  vi.spyOn(api, "getPanel").mockResolvedValue(
    basePanel({
      tomas_pendientes: [{ horario_id: 1, farmaco: "Metformina", hora: "08:00" }],
    }),
  );
  render(<Panel pacienteId={1} />);
  expect(await screen.findByText(/Metformina/)).toBeInTheDocument();
});

test("renders adherencia_7_dias as a percentage", async () => {
  vi.spyOn(api, "getPanel").mockResolvedValue(basePanel({ adherencia_7_dias: 82.5 }));
  render(<Panel pacienteId={1} />);
  expect(await screen.findByText(/82.5\s*%/)).toBeInTheDocument();
});

test("muestra la tendencia de adherencia junto al porcentaje", async () => {
  vi.spyOn(api, "getPanel").mockResolvedValue(
    basePanel({ adherencia_7_dias: 50, adherencia_tendencia: "mejor" }),
  );
  render(<Panel pacienteId={1} />);
  await screen.findByText(/50\s*%/);
  expect(screen.getByText(/mejor/i)).toBeInTheDocument();
});

test('shows "ninguna" when proximas_citas is empty', async () => {
  vi.spyOn(api, "getPanel").mockResolvedValue(basePanel({ proximas_citas: [] }));
  render(<Panel pacienteId={1} />);
  await screen.findByText(/adherencia/i);
  expect(screen.getByText(/ninguna/i)).toBeInTheDocument();
});

test("renders proximas_citas details when present", async () => {
  vi.spyOn(api, "getPanel").mockResolvedValue(
    basePanel({
      proximas_citas: [
        {
          id: 5,
          motivo: "Revision cardiologica",
          fecha_hora: "2026-11-10T09:30:00Z",
          lugar: "Hospital Central",
          acompana: true,
        },
      ],
    }),
  );
  render(<Panel pacienteId={1} />);
  expect(await screen.findByText(/Revision cardiologica/)).toBeInTheDocument();
  expect(screen.getByText(/Hospital Central/)).toBeInTheDocument();
});

test("pinta hasta 3 proximas citas", async () => {
  vi.spyOn(api, "getPanel").mockResolvedValue(
    basePanel({
      proximas_citas: [
        { id: 1, motivo: "Cita uno", fecha_hora: "2026-11-10T09:30:00Z", lugar: "" },
        { id: 2, motivo: "Cita dos", fecha_hora: "2026-11-11T09:30:00Z", lugar: "" },
        { id: 3, motivo: "Cita tres", fecha_hora: "2026-11-12T09:30:00Z", lugar: "" },
      ],
    }),
  );
  render(<Panel pacienteId={1} />);
  expect(await screen.findByText(/Cita uno/)).toBeInTheDocument();
  expect(screen.getByText(/Cita dos/)).toBeInTheDocument();
  expect(screen.getByText(/Cita tres/)).toBeInTheDocument();
});

test("renders notas_recientes", async () => {
  vi.spyOn(api, "getPanel").mockResolvedValue(
    basePanel({
      notas_recientes: [
        { id: 9, paciente: 1, autor: 2, texto: "Durmio bien anoche", creado_en: "2026-11-02T20:00:00Z", eliminada: false },
      ],
    }),
  );
  render(<Panel pacienteId={1} />);
  expect(await screen.findByText(/Durmio bien anoche/)).toBeInTheDocument();
});

test("clicking the register button calls registrarToma and removes the toma from the list", async () => {
  const user = userEvent.setup();
  vi.spyOn(api, "getPanel").mockResolvedValue(
    basePanel({
      tomas_pendientes: [{ horario_id: 42, farmaco: "Ibuprofeno", hora: "09:00" }],
    }),
  );
  const registrarToma = vi.spyOn(api, "registrarToma").mockResolvedValue({ ok: true });

  render(<Panel pacienteId={1} />);
  const item = await screen.findByText(/Ibuprofeno/);
  const row = item.closest("li");
  const button = within(row).getByRole("button", { name: /registrar/i });

  await user.click(button);

  expect(registrarToma).toHaveBeenCalledWith(42);
  await screen.findByText(/sin tomas pendientes/i);
  expect(screen.queryByText(/Ibuprofeno/)).not.toBeInTheDocument();
});

test("shows an error message and keeps the toma when registrarToma fails", async () => {
  const user = userEvent.setup();
  vi.spyOn(api, "getPanel").mockResolvedValue(
    basePanel({
      tomas_pendientes: [{ horario_id: 7, farmaco: "Paracetamol", hora: "10:00" }],
    }),
  );
  vi.spyOn(api, "registrarToma").mockRejectedValue(new Error("network down"));

  render(<Panel pacienteId={1} />);
  const item = await screen.findByText(/Paracetamol/);
  const row = item.closest("li");
  const button = within(row).getByRole("button", { name: /registrar/i });

  await user.click(button);

  expect(await screen.findByText(/no se pudo registrar/i)).toBeInTheDocument();
  expect(screen.getByText(/Paracetamol/)).toBeInTheDocument();
});

test("el boton Deshacer aparece tras registrar y desaparece tras usarlo", async () => {
  const user = userEvent.setup();
  vi.spyOn(api, "getPanel").mockResolvedValue(
    basePanel({
      tomas_pendientes: [{ horario_id: 42, farmaco: "Ibuprofeno", hora: "09:00" }],
    }),
  );
  vi.spyOn(api, "registrarToma").mockResolvedValue({ ok: true });
  const undoRegistrarToma = vi
    .spyOn(api, "undoRegistrarToma")
    .mockResolvedValue({ ok: true });

  render(<Panel pacienteId={1} />);
  const item = await screen.findByText(/Ibuprofeno/);
  await user.click(within(item.closest("li")).getByRole("button", { name: /registrar/i }));

  const deshacerButton = await screen.findByRole("button", { name: /deshacer/i });
  await user.click(deshacerButton);

  expect(undoRegistrarToma).toHaveBeenCalledWith(42);
  await screen.findByText(/Ibuprofeno/);
  expect(screen.queryByRole("button", { name: /deshacer/i })).not.toBeInTheDocument();
});

test("shows an error message when the panel fails to load", async () => {
  vi.spyOn(api, "getPanel").mockRejectedValue(new Error("boom"));
  render(<Panel pacienteId={1} />);
  expect(await screen.findByText(/no se pudo cargar/i)).toBeInTheDocument();
});

test("shows a loading skeleton while the panel has not loaded yet", async () => {
  vi.spyOn(api, "getPanel").mockReturnValue(new Promise(() => {}));
  const { container } = render(<Panel pacienteId={1} />);
  expect(container.querySelectorAll(".skeleton-line").length).toBeGreaterThan(0);
});

describe("empty states", () => {
  test('shows "sin tomas pendientes" and "sin notas recientes" when both lists are empty', async () => {
    vi.spyOn(api, "getPanel").mockResolvedValue(basePanel());
    render(<Panel pacienteId={1} />);
    expect(await screen.findByText(/sin tomas pendientes/i)).toBeInTheDocument();
    expect(screen.getByText(/sin notas recientes/i)).toBeInTheDocument();
  });
});
