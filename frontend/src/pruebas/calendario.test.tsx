import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { Periodo } from "../componentes/Periodo";

const abrirCalendario = vi.fn();
beforeEach(() => {
  abrirCalendario.mockClear();
  HTMLInputElement.prototype.showPicker = abrirCalendario; // jsdom no lo implementa
});

/** El campo nativo, oculto, que aporta el calendario. */
const calendario = (i: number) => document.querySelectorAll<HTMLInputElement>('input[type="date"]')[i];
const mostrar = () => {
  const alAplicar = vi.fn();
  render(<Periodo etiquetas={{ desde: "Desde", hasta: "Hasta" }} alAplicar={alAplicar} />);
  return alAplicar;
};

test("elegir en el calendario completa el campo y aplica el filtro", async () => {
  const alAplicar = mostrar();
  await userEvent.click(screen.getByRole("button", { name: "Calendario: Desde" }));
  expect(abrirCalendario).toHaveBeenCalledTimes(1);
  // Al recorrer con las flechas todavía no se aplica: cerraría el calendario
  fireEvent.input(calendario(0), { target: { value: "2026-11-30" } });
  expect(alAplicar).not.toHaveBeenCalled();
  fireEvent.change(calendario(0), { target: { value: "2026-12-01" } });
  expect(screen.getByLabelText("Desde")).toHaveValue("01/12/2026");
  expect(screen.getByLabelText("Desde")).toHaveFocus();
  expect(alAplicar).toHaveBeenCalledWith({ desde: "2026-12-01", hasta: "" });
  // «Hasta» no ofrece fechas anteriores
  expect(calendario(1)).toHaveAttribute("min", "2026-12-01");
});

test("se abre en la fecha ya escrita, también con Alt + flecha abajo", async () => {
  mostrar();
  await userEvent.type(screen.getByLabelText("Desde"), "15/11/2026{Alt>}{ArrowDown}{/Alt}");
  expect(abrirCalendario).toHaveBeenCalledTimes(1);
  expect(calendario(0)).toHaveValue("2026-11-15");
});

test("borrar en el calendario quita la fecha", async () => {
  const alAplicar = mostrar();
  await userEvent.type(screen.getByLabelText("Desde"), "15/11/2026{Enter}");
  await userEvent.click(screen.getByRole("button", { name: "Calendario: Desde" }));
  fireEvent.change(calendario(0), { target: { value: "" } });
  expect(screen.getByLabelText("Desde")).toHaveValue("");
  expect(alAplicar).toHaveBeenLastCalledWith({ desde: "", hasta: "" });
});

test("con Tab se pasa directo al campo siguiente", async () => {
  mostrar();
  await userEvent.click(screen.getByLabelText("Desde"));
  await userEvent.tab();
  expect(screen.getByLabelText("Hasta")).toHaveFocus();
});
