import { expect, test } from "vitest";

import { leerFecha, mostrarCantidad, mostrarFecha } from "../formato";

test.each([
  ["30/06/2027", "2027-06-30"],
  ["1/6/2027", "2027-06-01"],
  ["30-06-2027", "2027-06-30"],
  ["30062027", "2027-06-30"],
  ["29/02/2028", "2028-02-29"],
  ["31/02/2027", null],
  ["29/02/2027", null],
  ["12/31/2027", null],
  ["30/06/27", null],
  ["hola", null],
])("leerFecha(%s) → %s", (texto, esperado) => {
  expect(leerFecha(texto)).toBe(esperado);
});

test("muestra fechas y cantidades", () => {
  expect(mostrarFecha("2027-06-30")).toBe("30/06/2027");
  expect(mostrarCantidad(1, "frasco")).toBe("1 frasco");
  expect(mostrarCantidad(1200, "unidad")).toBe("1.200 unidades");
  expect(mostrarCantidad(0, "par")).toBe("0 pares");
});
