# Contrato de la API de HemoStock

Versión 1.1 (propuesta) · Basado en la sección 4.2 de la especificación de interfaces y en los RF del SRS.

Este documento es el acuerdo entre el frontend y el backend. Las dos partes deben respetarlo tal cual. Si hay que cambiarlo, el cambio va en un pull request propio que aprueban las dos.

---

## 1. Convenciones generales

- **URL base:** `/api`. En desarrollo, `http://localhost:8000/api`.
- **Formato:** JSON en UTF-8. Los nombres de los campos van en español y en camelCase (`fechaVencimiento`).
- **Métodos:**
  - `GET` consulta.
  - `POST` crea.
  - `PUT` modifica, y también activa o desactiva un usuario o producto (campo `activo`).
  - `PATCH` cambia un estado puntual (marcar una alerta como revisada).
- **Fechas y horas:**
  - Las fechas van como `"2027-06-30"` y las fechas con hora, en ISO 8601 con zona de Chile: `"2026-12-21T10:42:05-03:00"`.
  - Las horas sueltas van como `"07:00"`, en formato de 24 horas.
  - El frontend muestra las fechas como `dd/mm/aaaa`.
- **Cantidades:** números enteros.
- **Fecha, hora y usuario de cada movimiento:** los pone siempre el servidor. El frontend nunca los envía.
- **Validación:** el backend valida todo, aunque el frontend ya lo haya hecho.
- **Documentación:** la API también se publica en formato OpenAPI en `http://localhost:8000/docs` (RNF-06). Si este documento y OpenAPI no coinciden, manda este documento y hay que corregir el backend.

### 1.1 Sesión

- `POST /auth/login` crea la sesión y responde con la cookie `hemostock_sesion` (`HttpOnly`, `SameSite=Lax` y `Secure` en producción).
- El frontend no lee la cookie, porque es `HttpOnly`: solo debe enviar cada solicitud con `credentials: "include"`.
- Todas las rutas, salvo `POST /auth/login`, requieren sesión.
- La sesión expira tras **15 minutos sin actividad**. Cada solicitud válida renueva el plazo, salvo las automáticas.
- Las solicitudes que el frontend hace solo, sin una acción del usuario (como consultar las alertas cada 60 segundos), llevan el encabezado `X-Consulta-Automatica: true`. El backend las responde igual, pero **no renueva la sesión**; si no, una pantalla abierta nunca expiraría.

### 1.2 Roles y tipos de producto

| Rol (`rol`) | Tipo de producto que puede registrar (`tipo`) |
|---|---|
| `tens` | `insumo` |
| `tm` | `reactivo` |
| `jefatura` | ninguno: no registra movimientos ni productos |

Si un usuario intenta operar sobre un producto de otro tipo, el backend responde `403 TIPO_NO_PERMITIDO`.

### 1.3 Listas paginadas

Las listas responden con este formato, de 20 en 20:

```json
{
  "items": [ ... ],
  "total": 57,
  "pagina": 1,
  "porPagina": 20
}
```

El parámetro `pagina` empieza en 1. Por defecto, es 1.

### 1.4 Advertencias

Algunas operaciones se guardan igual, pero incluyen una advertencia que el frontend muestra en amarillo:

```json
"advertencias": [
  { "codigo": "VENCIMIENTO_CERCANO", "mensaje": "La fecha de vencimiento está dentro del plazo de aviso (30 días)." }
]
```

Para mostrarla **antes** de confirmar, el frontend usa los datos que ya tiene: el plazo de aviso viene en `GET /auth/me`, y el lote sugerido, en `GET /productos/{id}/lotes`.

### 1.5 Idempotencia

Cada solicitud que crea un movimiento (entrada, salida o ajuste) lleva un campo `idCliente`, un UUID generado en el navegador con `crypto.randomUUID()`.

- Si el backend recibe un `idCliente` que ya existe, **no crea otro movimiento**: responde `200` con el movimiento original.
- El frontend genera un `idCliente` nuevo para cada registro y lo reutiliza solo si reintenta ese mismo registro.

### 1.6 Errores

Todos los errores tienen el mismo formato:

```json
{
  "error": "STOCK_INSUFICIENTE",
  "mensaje": "La cantidad supera el stock del lote (8 unidades disponibles).",
  "campo": "cantidad"
}
```

- `error`: código fijo, que el frontend usa para decidir qué hacer.
- `mensaje`: texto en español para el usuario. El frontend lo muestra tal cual.
- `campo`: opcional. Indica qué campo marcar en rojo.

| HTTP | Código | Cuándo | Qué hace el frontend |
|---|---|---|---|
| 400 | `DATO_INVALIDO` | Campo vacío, tipo incorrecto o valor fuera de rango | Marca `campo` en rojo con el `mensaje` |
| 400 | `PERIODO_INVALIDO` | La fecha `desde` es posterior a `hasta` | Marca las fechas |
| 401 | `NO_AUTENTICADO` | No hay sesión | Va a la pantalla de login |
| 401 | `SESION_EXPIRADA` | Pasaron 15 minutos sin actividad | Va al login con el aviso "Su sesión expiró" |
| 401 | `CREDENCIALES_INVALIDAS` | Usuario o contraseña incorrectos | Muestra el mensaje en el login |
| 401 | `TARJETA_NO_RECONOCIDA` | La tarjeta no está registrada | Muestra el mensaje y ofrece usuario y contraseña |
| 403 | `USUARIO_INACTIVO` | El usuario está desactivado | Muestra el mensaje en el login |
| 403 | `SIN_PERMISO` | El rol no puede usar esa función | "No tiene permiso para realizar esta acción." |
| 403 | `TIPO_NO_PERMITIDO` | El producto es de otro tipo (por ejemplo, un TENS con un reactivo) | Muestra el mensaje, que indica qué rol puede hacerlo |
| 404 | `PRODUCTO_NO_ENCONTRADO` | El código de barras no existe | En una entrada, ofrece registrar el producto; en una salida, informa que no existe |
| 404 | `NO_ENCONTRADO` | No existe el recurso pedido (movimiento, alerta, usuario) | Muestra el mensaje |
| 409 | `PRODUCTO_INACTIVO` | El producto está desactivado | Muestra el mensaje |
| 409 | `CODIGO_DUPLICADO` | Ya existe un producto con ese código de barras | Muestra el producto existente (viene en `detalle`) |
| 409 | `LOTE_VENCIDO` | Entrada con fecha pasada, o uso de un lote vencido | En una salida, ofrece cambiar a "Baja" |
| 409 | `VENCIMIENTO_DISTINTO` | El lote ya existe con otra fecha de vencimiento | Marca la fecha |
| 409 | `STOCK_INSUFICIENTE` | La cantidad supera el stock del lote, o un ajuste lo dejaría en negativo | Marca la cantidad; el mensaje trae el stock disponible |
| 409 | `SIN_STOCK` | El producto no tiene ningún lote con stock | Muestra el mensaje (posible diferencia con el stock físico) |
| 409 | `MOVIMIENTO_YA_AJUSTADO` | El movimiento ya tiene un ajuste | Muestra el ajuste existente (viene en `detalle`) |
| 409 | `PRODUCTO_CON_STOCK` | Se intenta desactivar un producto con stock | Muestra el mensaje |
| 409 | `NOMBRE_USUARIO_DUPLICADO` · `TARJETA_DUPLICADA` | El dato ya pertenece a otro usuario | Marca el campo |
| 409 | `ULTIMA_JEFATURA` | Se intenta desactivar al único usuario jefatura activo, o cambiar su rol | Muestra el mensaje |
| 423 | `CUENTA_BLOQUEADA` | 5 intentos fallidos seguidos | Muestra los minutos restantes (`detalle.minutosRestantes`) |
| 500 | `ERROR_INTERNO` | Falla inesperada | Muestra el `mensaje`, que dice si falló al guardar, consultar, descargar o ingresar. Conserva lo escrito |

Algunos errores incluyen un objeto `detalle` con datos extra. Se indica en cada ruta.

---

## 2. Objetos comunes

**Usuario (resumen)**
```json
{ "id": 3, "nombreCompleto": "Usuario TENS de prueba", "nombreUsuario": "tens1", "rol": "tens" }
```

**Producto**
```json
{
  "id": 12,
  "codigoBarras": "7801234567890",
  "nombre": "Reactivo anti-D",
  "tipo": "reactivo",
  "unidadMedida": "frasco",
  "stockMinimo": 5,
  "stockDisponible": 30,
  "estado": "disponible",
  "estados": ["disponible"],
  "activo": true
}
```

- `stockMinimo` es `null` mientras la jefatura no lo configure.
- `stockDisponible` suma solo los lotes no vencidos.
- `estados` trae **todas** las condiciones que cumple el producto, en este orden: `vencido`, `por_vencer`, `stock_bajo`. Si no cumple ninguna, trae solo `disponible`.
- `estado` es la principal, es decir, la primera de `estados`.

**Lote**
```json
{
  "id": 40,
  "codigoLote": "L2026-0417",
  "fechaVencimiento": "2027-06-30",
  "stock": 30,
  "diasRestantes": 183,
  "estado": "disponible",
  "sugerido": true
}
```

- `estado` puede ser `disponible`, `por_vencer` o `vencido`.
- `sugerido` es `true` en el lote no vencido con stock que vence primero.

**Movimiento**
```json
{
  "id": 1534,
  "tipo": "entrada",
  "producto": { "id": 12, "nombre": "Reactivo anti-D", "tipo": "reactivo" },
  "lote": { "id": 40, "codigoLote": "L2026-0417", "fechaVencimiento": "2027-06-30" },
  "cantidad": 20,
  "variacionStock": 20,
  "stockLote": 30,
  "usuario": { "id": 4, "nombreCompleto": "Usuario TM de prueba" },
  "fechaHora": "2026-12-21T10:42:05-03:00",
  "documentoRespaldo": "FAC-55821",
  "motivo": null,
  "comentario": null,
  "movimientoOriginalId": null,
  "ajusteId": null
}
```

- `tipo` puede ser `entrada`, `uso`, `baja` o `ajuste`.
- `comentario` es el texto opcional que se escribe al registrar una baja.
- `variacionStock` tiene signo: `+` suma y `-` resta.
- `stockLote` es el stock del lote después de este movimiento.
- `ajusteId` es el id del ajuste que corrigió este movimiento, si existe.

---

## 3. Autenticación (RF-04)

### `POST /auth/login`

Sin sesión. Se envía **uno de los dos** formatos:

```json
{ "nombreUsuario": "tens1", "contrasena": "hemostock123" }
```
```json
{ "idTarjeta": "TARJ-0001" }
```

**200**, con la cookie de sesión:
```json
{
  "usuario": { "id": 3, "nombreCompleto": "Usuario TENS de prueba", "nombreUsuario": "tens1", "rol": "tens" },
  "configuracion": { "plazoAvisoDias": 30 }
}
```

**Errores:** `400 DATO_INVALIDO`, `401 CREDENCIALES_INVALIDAS`, `401 TARJETA_NO_RECONOCIDA`, `403 USUARIO_INACTIVO`, `423 CUENTA_BLOQUEADA` (con `detalle: { "minutosRestantes": 12 }`).

### `POST /auth/logout`

Cierra la sesión y borra la cookie. **204**, sin cuerpo.

### `GET /auth/me`

Devuelve el usuario de la sesión actual. El frontend la llama al cargar la página, para saber si hay sesión y qué menú mostrar.

**200:** igual que la respuesta del login. **Errores:** `401 NO_AUTENTICADO`, `401 SESION_EXPIRADA`.

---

## 4. Productos y lotes (RF-06, RF-08)

### `GET /productos?codigo={codigoBarras}`

**Rol:** todos. Busca un producto por su código de barras. Se usa al leer un código en una entrada, una salida o el inventario.

**200:** un objeto Producto.

**Errores:**
- `404 PRODUCTO_NO_ENCONTRADO`.
- `409 PRODUCTO_INACTIVO`.

Esta ruta **no** revisa si el tipo del producto corresponde al rol, para que cualquiera pueda consultar. Si no corresponde, el frontend puede avisar comparando `tipo` con el rol. El backend lo vuelve a revisar al registrar el movimiento.

### `POST /productos`

**Rol:** TENS y TM. Registra un producto nuevo. El `tipo` no se envía: el backend lo asigna según el rol.

```json
{ "codigoBarras": "7801234567890", "nombre": "Reactivo anti-D", "unidadMedida": "frasco" }
```

- `nombre`: obligatorio, máximo 120 caracteres.
- `unidadMedida`: `unidad`, `caja`, `frasco`, `kit`, `bolsa`, `par` o `rollo`.

**201:** un objeto Producto, con `stockMinimo: null`.

**Errores:**
- `400 DATO_INVALIDO`.
- `403 SIN_PERMISO`.
- `409 CODIGO_DUPLICADO`, con `detalle: { "producto": { ...Producto } }`.

### `PUT /productos/{id}`

**Rol:** TENS y TM, solo productos de su tipo. Edita o desactiva un producto. Se envían solo los campos que cambian:

```json
{ "nombre": "Reactivo anti-D monoclonal", "unidadMedida": "frasco", "activo": false }
```

**200:** el objeto Producto actualizado.

**Errores:**
- `400 DATO_INVALIDO`.
- `403 TIPO_NO_PERMITIDO`.
- `404 NO_ENCONTRADO`.
- `409 PRODUCTO_CON_STOCK`, si se intenta desactivar un producto que tiene stock.

### `GET /productos/{id}/lotes?incluirVencidos=false`

**Rol:** todos. Lista los lotes **con stock** del producto, ordenados por fecha de vencimiento, del más próximo al más lejano.

- Con `incluirVencidos=false` (valor por defecto), se usa en las salidas por uso.
- Con `incluirVencidos=true`, se usa en las bajas y en el detalle del inventario.

**200:**
```json
{ "producto": { ...Producto }, "lotes": [ { ...Lote }, { ...Lote } ] }
```

**Errores:** `404 NO_ENCONTRADO`.

### `GET /productos/{id}/movimientos?pagina=1` (RF-12)

**Rol:** TENS y TM, solo productos de su tipo. Es el historial del producto, para elegir el movimiento que se va a corregir, aunque lo haya registrado otra persona. La jefatura usa `GET /movimientos`.

**200:** lista paginada de objetos Movimiento, del más reciente al más antiguo.

**Errores:** `403 SIN_PERMISO`, `403 TIPO_NO_PERMITIDO`, `404 NO_ENCONTRADO`.

---

## 5. Movimientos (RF-01, RF-02, RF-12, RF-09)

### `POST /movimientos/entradas` (RF-01)

**Rol:** TENS y TM.

```json
{
  "codigoBarras": "7801234567890",
  "lote": "L2026-0417",
  "fechaVencimiento": "2027-06-30",
  "cantidad": 20,
  "documentoRespaldo": "FAC-55821",
  "idCliente": "3f9c2a1e-8b7d-4e2f-9a51-0c6d7e8f9a10"
}
```

**Validaciones:**
- `cantidad`: entero mayor que 0.
- `fechaVencimiento`: posterior a hoy.
- `lote` y `documentoRespaldo`: obligatorios, alfanuméricos. También aceptan espacios, guiones, guiones bajos, puntos y `/`.
- Si el lote no existe para ese producto, se crea.

**201** (o **200**, si el `idCliente` ya existía):
```json
{
  "idMovimiento": 1534,
  "producto": "Reactivo anti-D",
  "lote": "L2026-0417",
  "stockLote": 30,
  "stockDisponible": 30,
  "usuario": "tm1",
  "fechaHora": "2026-12-21T10:42:05-03:00",
  "advertencias": []
}
```

**Posible advertencia:** `VENCIMIENTO_CERCANO`.

**Errores:**
- `400 DATO_INVALIDO`.
- `403 TIPO_NO_PERMITIDO`.
- `404 PRODUCTO_NO_ENCONTRADO`.
- `409 PRODUCTO_INACTIVO`.
- `409 LOTE_VENCIDO`.
- `409 VENCIMIENTO_DISTINTO`.

### `POST /movimientos/salidas` (RF-02)

**Rol:** TENS y TM.

```json
{
  "tipo": "uso",
  "loteId": 40,
  "cantidad": 2,
  "motivoBaja": null,
  "comentario": null,
  "idCliente": "a1b2c3d4-..."
}
```

- `tipo`: `uso` o `baja`.
- `cantidad`: entero mayor que 0, y no mayor que el stock del lote. Si no se envía, es 1.
- `motivoBaja`: obligatorio si `tipo` es `baja`. Puede ser `vencido`, `danado` u `otro`.
- `comentario`: opcional.

**201 / 200:** igual que en la entrada, con `stockLote` y `stockDisponible` después de la salida.

**Posible advertencia:** `LOTE_NO_SUGERIDO`, si se eligió un lote distinto al que vence primero.

**Errores:**
- `400 DATO_INVALIDO` (por ejemplo, una baja sin motivo, con `campo: "motivoBaja"`).
- `403 TIPO_NO_PERMITIDO`.
- `404 NO_ENCONTRADO`.
- `409 LOTE_VENCIDO`, si se intenta registrar un uso desde un lote vencido.
- `409 STOCK_INSUFICIENTE`, con `detalle: { "stockLote": 8 }`.
- `409 SIN_STOCK`.

### `POST /movimientos/{id}/ajustes` (RF-12)

**Rol:** TENS y TM, solo productos de su tipo. Corrige un movimiento de entrada, uso o baja.

```json
{ "cantidadCorregida": 18, "motivo": "Se registraron 20 unidades, pero llegaron 18.", "idCliente": "..." }
```

- `cantidadCorregida`: entero mayor o igual a 0.
- `motivo`: mínimo 10 caracteres.

**201 / 200:**
```json
{
  "idMovimiento": 1601,
  "movimientoOriginalId": 1534,
  "variacionStock": -2,
  "stockLote": 28,
  "usuario": "tm1",
  "fechaHora": "2026-12-22T09:10:00-03:00",
  "advertencias": []
}
```

**Errores:**
- `400 DATO_INVALIDO`.
- `403 TIPO_NO_PERMITIDO`.
- `404 NO_ENCONTRADO`.
- `409 MOVIMIENTO_YA_AJUSTADO`, con `detalle: { "ajusteId": 1601 }`, si el movimiento ya fue corregido o es un ajuste.
- `409 PRODUCTO_INACTIVO`, si el producto está desactivado: hay que reactivarlo antes.
- `409 STOCK_INSUFICIENTE`, si el ajuste dejaría el lote en negativo.

### `GET /movimientos` (RF-09)

**Rol:** jefatura. Es el historial de movimientos (trazabilidad).

**Parámetros (todos opcionales):**
- `producto` (id) y `lote` (id).
- `codigoLote`: código del lote tal como aparece en el envase, sin distinguir mayúsculas. Si varios productos tienen un lote con ese código, los incluye todos.
- `desde` y `hasta` (fechas).
- `usuario` (id).
- `tipo`: `entrada`, `uso`, `baja` o `ajuste`.
- `orden`: `fechaHora` (por defecto), `tipo`, `producto`, `lote`, `cantidad`, `stockLote`, `usuario` o `motivo`; con `-` delante es descendente. Las filas sin el dato van al final.
- `pagina`.

**200:** lista paginada de objetos Movimiento, en orden cronológico si no se indica otro. Cada movimiento incluye `stockLote`, el stock del lote después de ese movimiento.

**Errores:** `400 DATO_INVALIDO`, `400 PERIODO_INVALIDO`, `403 SIN_PERMISO`.

### `GET /movimientos/recientes`

**Rol:** TENS y TM. Lista los últimos 20 movimientos que registró el usuario de la sesión. La pantalla de ajuste la usa como acceso rápido; para los demás movimientos, usa `GET /productos/{id}/movimientos`.

**200:** `{ "items": [ { ...Movimiento } ] }`.

---

## 6. Inventario (RF-08)

### `GET /inventario`

**Rol:** todos.

**Parámetros (todos opcionales):**

| Parámetro | Valores | Valor por defecto |
|---|---|---|
| `q` | Texto de búsqueda en nombre, código de barras o código de un lote con stock, de mínimo 2 caracteres | — |
| `tipo` | `insumo` o `reactivo` | todos |
| `estado` | `disponible`, `stock_bajo`, `por_vencer` o `vencido`. Incluye los productos que tienen ese valor en `estados` | todos |
| `venceDesde` y `venceHasta` | Fechas, ambas incluidas. Productos con algún lote con stock que vence en ese rango; se puede enviar solo una | — |
| `activo` | `true` o `false`. Con `false`, lista los productos desactivados, para poder reactivarlos | `true` |
| `orden` | `nombre`, `tipo`, `stockDisponible`, `stockMinimo`, `proximoVencimiento`, `loteProximo` o `estado` (del más urgente al menos urgente); con `-` delante es descendente (`-stockDisponible`). Los productos sin el dato van al final | `nombre` |
| `pagina` | número | 1 |

**200:** lista paginada. Cada ítem es un objeto Producto con dos campos extra del lote no vencido que vence primero: `proximoVencimiento` (fecha o `null`) y `loteProximo` (código del lote o `null`).

Para ver el detalle de los lotes de un producto, se usa `GET /productos/{id}/lotes?incluirVencidos=true`.

**Errores:** `400 DATO_INVALIDO`, si `q` tiene menos de 2 caracteres, o `estado` u `orden` no son válidos; `400 PERIODO_INVALIDO`, si `venceDesde` es posterior a `venceHasta`.

---

## 7. Alertas (RF-03)

### `GET /alertas`

**Rol:** todos. El TENS recibe solo las alertas de insumos, el TM las de reactivos y la jefatura todas.

**Parámetros (opcionales):**
- `activa`: por defecto `true`.
- `tipo`: `stock_bajo`, `proximo_vencimiento` o `vencido`.
- `tipoProducto`: `insumo` o `reactivo`. Le sirve a la jefatura, que ve las alertas de ambos.
- `orden`: `creadaEn`, `tipo` (del más urgente al menos urgente), `producto`, `tipoProducto`, `lote`, `stockLote`, `stockDisponible`, `stockMinimo`, `diasRestantes`, `revisadaEn` o `cerradaEn`; con `-` delante es descendente. Por defecto, `-creadaEn`. Las filas sin el dato van al final.
- `pagina`.

**200:**
```json
{
  "items": [
    {
      "id": 77,
      "tipo": "stock_bajo",
      "producto": { "id": 12, "nombre": "Reactivo anti-D", "tipo": "reactivo" },
      "lote": null,
      "stockDisponible": 3,
      "stockMinimo": 5,
      "diasRestantes": null,
      "activa": true,
      "creadaEn": "2026-12-20T07:00:02-03:00",
      "revisadaPor": null,
      "revisadaEn": null,
      "cerradaEn": null
    }
  ],
  "total": 4,
  "pagina": 1,
  "porPagina": 20,
  "resumen": { "stock_bajo": 1, "proximo_vencimiento": 2, "vencido": 1 }
}
```

En las alertas de vencimiento, `lote` trae `{ id, codigoLote, fechaVencimiento, stock }` y `diasRestantes` tiene un valor.

`resumen` cuenta todas las alertas activas del rol, sin aplicar los filtros. Sin filtros, `total` es el número del contador del menú. El frontend lo consulta al cargar cada pantalla y cada 60 segundos; estas últimas consultas llevan `X-Consulta-Automatica: true` (sección 1.1).

### `PATCH /alertas/{id}/revisada`

**Rol:** todos, solo sus propias alertas. Sin cuerpo. Marca la alerta como revisada; no la cierra. Si era de próximo vencimiento y el lote vence, la alerta pasa a `vencido` y vuelve a quedar sin revisar.

**200:** la alerta actualizada, con `revisadaPor: { id, nombreCompleto }` y `revisadaEn`.

**Errores:** `403 TIPO_NO_PERMITIDO`, `404 NO_ENCONTRADO`.

---

## 8. Reportes (RF-10)

### `GET /reportes/consumo`

**Rol:** jefatura.

**Parámetros:**
- `desde` y `hasta`: fechas obligatorias.
- `tipo`, `producto` y `usuario`: opcionales.
- `formato`: `json`, `pdf` o `xlsx`. Por defecto, `json`.

**200 con `formato=json`:**
```json
{
  "periodo": { "desde": "2026-11-01", "hasta": "2026-11-30" },
  "indicadores": { "movimientos": 412, "productosBajoMinimo": 3, "unidadesDadasDeBaja": 15 },
  "productos": [
    {
      "producto": { "id": 12, "nombre": "Reactivo anti-D", "tipo": "reactivo", "unidadMedida": "frasco" },
      "entradas": 40,
      "usos": 28,
      "bajas": 2,
      "consumo": 27,
      "stockActual": 30,
      "stockMinimo": 5
    }
  ]
}
```

- `consumo` = usos + ajustes sobre usos. Puede ser negativo si en el período se ajustó un uso anterior.
- `productosBajoMinimo` considera los filtros de tipo y producto.
- Las bajas se cuentan aparte, como pérdidas.

**200 con `formato=pdf` o `xlsx`:** el archivo, con su `Content-Type` y el encabezado `Content-Disposition: attachment; filename="Reporte_consumo_2026-11-01_2026-11-30.pdf"`. El frontend descarga la respuesta como `blob`.

Si no hay movimientos en el período, responde `200` con `productos: []`, y el frontend muestra "Sin movimientos en el período".

**Errores:** `400 PERIODO_INVALIDO`, `403 SIN_PERMISO`.

---

## 9. Configuración (RF-11)

### `GET /configuracion`

**Rol:** jefatura.

**200:**
```json
{
  "plazoAvisoDias": 30,
  "horaRevision": "07:00",
  "actualizadoPor": { "id": 1, "nombreCompleto": "Usuario jefatura de prueba" },
  "actualizadoEn": "2026-12-15T12:00:00-03:00",
  "productosPendientes": [ { "id": 25, "codigoBarras": "780...", "nombre": "Tubos EDTA 4 ml", "tipo": "insumo" } ]
}
```

`productosPendientes` son los productos que todavía no tienen stock mínimo.

### `PUT /configuracion`

**Rol:** jefatura.

```json
{ "plazoAvisoDias": 45, "horaRevision": "06:30" }
```

- `plazoAvisoDias`: entre 1 y 180.
- `horaRevision`: en formato `hh:mm`.

**200:** igual que el GET. Al guardar, las alertas se recalculan.

**Errores:** `400 DATO_INVALIDO`, `403 SIN_PERMISO`.

### `PUT /productos/{id}/stock-minimo`

**Rol:** jefatura.

```json
{ "stockMinimo": 5 }
```

`stockMinimo` debe ser un entero entre 0 y 1.000.000.

**200:** el objeto Producto actualizado. Las alertas de ese producto se recalculan.

**Errores:** `400 DATO_INVALIDO`, `403 SIN_PERMISO`, `404 NO_ENCONTRADO`.

---

## 10. Usuarios (RF-07)

### `GET /usuarios?activo=&rol=&pagina=`

**Rol:** jefatura.

**200:** lista paginada:
```json
{ "id": 3, "nombreCompleto": "Usuario TENS de prueba", "nombreUsuario": "tens1", "rol": "tens", "tieneTarjeta": true, "activo": true }
```

La lista nunca incluye la contraseña, y del id de tarjeta solo indica si el usuario tiene una (`tieneTarjeta`).

### `POST /usuarios`

**Rol:** jefatura.

```json
{ "nombreCompleto": "Usuario nuevo", "nombreUsuario": "tens2", "contrasena": "clave-inicial", "rol": "tens", "idTarjeta": "TARJ-0004" }
```

- `contrasena`: mínimo 8 caracteres.
- `idTarjeta`: opcional.

**201:** el usuario creado, con el mismo formato de la lista.

**Errores:**
- `400 DATO_INVALIDO`.
- `409 NOMBRE_USUARIO_DUPLICADO`.
- `409 TARJETA_DUPLICADA`.

### `PUT /usuarios/{id}`

**Rol:** jefatura. Se envían solo los campos que cambian: `nombreCompleto`, `rol`, `idTarjeta`, `contrasena` o `activo`. Con `"activo": false` se desactiva el usuario; los usuarios no se eliminan. Con `"idTarjeta": null` se le quita la tarjeta.

**200:** el usuario actualizado.

**Errores:**
- `400 DATO_INVALIDO`.
- `404 NO_ENCONTRADO`.
- `409 TARJETA_DUPLICADA`.
- `409 ULTIMA_JEFATURA`.

---

## 11. Resumen de rutas

| Método y ruta | RF | Rol |
|---|---|---|
| `POST /auth/login` | RF-04 | sin sesión |
| `POST /auth/logout` · `GET /auth/me` | RF-04 | todos |
| `GET /productos?codigo=` | RF-01, RF-02 | todos |
| `POST /productos` · `PUT /productos/{id}` | RF-06 | TENS, TM |
| `GET /productos/{id}/lotes` | RF-02, RF-08 | todos |
| `GET /productos/{id}/movimientos` | RF-12 | TENS, TM |
| `PUT /productos/{id}/stock-minimo` | RF-11 | jefatura |
| `POST /movimientos/entradas` | RF-01 | TENS, TM |
| `POST /movimientos/salidas` | RF-02 | TENS, TM |
| `POST /movimientos/{id}/ajustes` | RF-12 | TENS, TM |
| `GET /movimientos/recientes` | RF-12 | TENS, TM |
| `GET /movimientos` | RF-09 | jefatura |
| `GET /inventario` | RF-08 | todos |
| `GET /alertas` · `PATCH /alertas/{id}/revisada` | RF-03 | todos (filtrado por rol) |
| `GET /reportes/consumo` | RF-10 | jefatura |
| `GET /configuracion` · `PUT /configuracion` | RF-11 | jefatura |
| `GET /usuarios` · `POST /usuarios` · `PUT /usuarios/{id}` | RF-07 | jefatura |

## Historial de cambios

| Versión | Fecha | Cambio | Aprobado por |
|---|---|---|---|
| 1.0 | 29/12/2026 | Versión inicial, a partir de la sección 4.2 de la especificación de interfaces | |
| 1.1 | 02/01/2027 | Propuesta para cumplir el SRS: `estados` y filtros por lote y vencimiento (RF-08), historial del producto (RF-12), `codigoLote` (RF-09), `tipoProducto` en alertas (RF-03), productos inactivos (RF-06), `comentario` de las bajas (RF-02), consultas automáticas que no renuevan la sesión (RF-04), orden por columna en inventario, historial y alertas (3.1.1), `loteProximo` en el inventario (RF-08), cantidad 1 por defecto en las salidas (RF-02), nueva revisión al vencer un lote (RF-03), quitar la tarjeta (RF-07) y rechazo de ajustes en productos inactivos (RF-12). No quita ni renombra campos | Pendiente |
