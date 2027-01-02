# Frontend de HemoStock

Las reglas comunes están en `../CLAUDE.md`. El diseño está en la especificación de interfaces y las rutas de la API, en `../docs/api.md`.

## Stack

React 18, TypeScript, Vite, React Router, `lucide-react` (íconos) e Inter (tipografía, servida desde el proyecto). Pruebas con Vitest y Testing Library. No agregues dependencias sin avisar.

## Comandos

```bash
npm install
npm run dev      # http://localhost:5173 · necesita la API en http://localhost:8000
npm test
npm run build    # revisa los tipos y compila
```

En desarrollo, Vite reenvía `/api` al backend. Para usar otra dirección, define `HEMOSTOCK_API`.

## Estructura

- `src/api/`: `cliente.ts` es el único lugar que usa `fetch`; `tipos.ts` tiene los formatos de `api.md`.
- `src/sesion/`: sesión actual, ingreso, salida y lectura de la tarjeta.
- `src/menu.ts`: opciones del menú y roles que las ven.
- `src/componentes/`: piezas comunes (`Marco`, `Mensaje`, `Campo`, `Dialogo`, `Estado`, `BuscarProducto`, `Tabla`, `Periodo`, `CampoFecha`).
- `src/registro.ts`: lo que comparten las pantallas que registran movimientos.
- `src/pantallas/`: una por pantalla. Se conectan en `PANTALLAS`, dentro de `App.tsx`.
- `src/estilos.css`: colores como variables. No escribas códigos de color en otro lugar.

## Reglas

- **Colores:** azul `#04386d` y rojo `#d12328`, los del logo. El azul va en el menú y en las acciones principales. El rojo del logo es solo un acento (franja, opción activa y contador): nunca va en botones, porque se confunde con un error. Los colores de estado son los de la especificación.
- **Sin recursos externos:** el sistema funciona sin internet.
- **Errores:** muestra el `mensaje` de la API tal como viene, con `mensajeDe(error)`.
- **Registros:** nunca se reintentan solos. Las consultas se reintentan una vez, y eso ya lo hace `cliente.ts`.
- **Consultas que nadie pidió** (como la de cada 60 segundos): van con `{ automatica: true }`, para no renovar la sesión.
- **Accesibilidad (WCAG 2.1 AA):** cada campo con etiqueta, todo usable con teclado, foco visible e información nunca solo por color.
