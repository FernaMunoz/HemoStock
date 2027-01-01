# HemoStock: backend del prototipo

Sistema de inventario de insumos y reactivos del Servicio de Medicina Transfusional del Hospital de Puerto Montt (HPM). Proyecto del curso de Ingeniería de Requerimientos (Valentina Huenchuñir y Fernanda Muñoz).

Esta etapa construye **solo el backend**: una API REST que después consumirá un frontend en React. Este archivo está en `backend/`. Las reglas comunes del proyecto están en `../CLAUDE.md`, y la especificación completa, en `../docs/` (SRS IEEE 830 y especificación de interfaces). **Las rutas y los formatos exactos de la API están en `../docs/api.md`, que es el contrato con el frontend.** Este archivo resume lo necesario para programar. Si algo de aquí contradice a `../docs/`, manda `../docs/` y avisa de la contradicción.

Trabaja solo dentro de `backend/`. No modifiques `../docs/` ni `../frontend/`.

## Stack

- Python 3.11+, FastAPI, Pydantic v2
- SQLAlchemy 2.0 (estilo `Mapped[...]`) y Alembic para migraciones
- PostgreSQL 16, levantado con Docker Compose
- argon2-cffi para contraseñas, APScheduler para la revisión diaria
- reportlab (PDF) y openpyxl (Excel) para los reportes
- pytest y httpx para las pruebas, contra una base PostgreSQL de prueba (no SQLite: se usan bloqueos de fila)
- Zona horaria: `America/Santiago` en toda la aplicación

## Comandos

```bash
docker compose -f ../docker-compose.yml up -d db   # base de datos
pip install -r requirements.txt
alembic upgrade head                     # migraciones
python -m app.seed                       # datos de prueba
uvicorn app.main:app --reload --host 127.0.0.1   # API en http://127.0.0.1:8000 (docs en /docs)
pytest                                   # todas las pruebas
pytest tests/test_entradas.py -x         # un archivo
ruff check . && ruff format .            # lint y formato
```

Mantén esta sección al día si cambian los comandos.

## Estructura

```
app/
  main.py            # crea la app, registra routers, manejador de errores, scheduler
  config.py          # configuración por variables de entorno (pydantic-settings)
  db.py              # engine, sesión y dependencia get_db
  models/            # modelos SQLAlchemy, uno por entidad
  schemas/           # modelos Pydantic de entrada y salida
  routers/           # un router por recurso (auth, productos, movimientos, inventario, alertas, reportes, configuracion, usuarios)
  services/          # reglas de negocio; los routers no tienen lógica
  security.py        # hash de contraseñas, sesiones, dependencias de rol
  errors.py          # excepción de dominio y códigos de error
  jobs.py            # revisión diaria de vencimientos
  seed.py
alembic/
tests/
```

## Reglas que no se negocian

1. **Los movimientos nunca se editan ni se borran.** No existe `PUT` ni `DELETE` sobre movimientos. Las correcciones son un movimiento nuevo de tipo `ajuste` (RF-12).
2. **Toda operación que cambia stock va en una sola transacción**, con `SELECT ... FOR UPDATE` sobre el lote. Si algo falla, se revierte completa (RNF-02).
3. **Los permisos se validan en el servidor** en cada endpoint, con una dependencia de rol. Además, en las operaciones sobre un producto se valida que su tipo corresponda al rol: TENS → `insumo`, TM → `reactivo` (RF-05). La jefatura no registra movimientos ni productos.
4. **Cada movimiento guarda usuario, fecha y hora del servidor.** El cliente nunca envía la fecha ni el usuario.
5. **Usuarios y productos no se eliminan**, se desactivan.
6. **No se guardan datos de pacientes.** De los funcionarios, solo lo necesario para autenticar y atribuir movimientos (Ley 19.628).
7. **Contraseñas con argon2** (hash con sal). Nunca en texto plano ni en logs.
8. **El backend valida todo**, aunque el frontend ya lo haya validado.

## Modelo de datos

Basado en la sección 3.2.13 del SRS. Tablas en español, `snake_case`.

| Tabla | Campos |
|---|---|
| `usuario` | id, nombre_completo, nombre_usuario (único), hash_contrasena, id_tarjeta (único, nulo), rol (`tens`, `tm`, `jefatura`), activo, intentos_fallidos, bloqueado_hasta (nulo), creado_en, actualizado_por, actualizado_en |
| `producto` | id, codigo_barras (único), nombre (máx. 120), tipo (`insumo`, `reactivo`), unidad_medida, stock_minimo (nulo = pendiente de configurar), activo, creado_por, creado_en, actualizado_por, actualizado_en |
| `lote` | id, producto_id, codigo_lote, fecha_vencimiento, stock (≥ 0, `CHECK`). Único (producto_id, codigo_lote) |
| `movimiento` | id, tipo (`entrada`, `uso`, `baja`, `ajuste`), lote_id, cantidad (> 0, o ≥ 0 en ajustes), variacion_stock (con signo), usuario_id, fecha_hora, documento_respaldo (obligatorio en entradas), motivo (obligatorio en bajas y ajustes), movimiento_original_id (solo en ajustes, único), id_cliente (UUID, único) |
| `alerta` | id, tipo (`stock_bajo`, `proximo_vencimiento`, `vencido`), producto_id, lote_id (nulo en stock bajo), activa, creada_en, revisada_por (nulo), revisada_en (nulo), cerrada_en (nulo) |
| `configuracion` | fila única: plazo_aviso_dias (1 a 180, por defecto 30), hora_revision (por defecto 07:00), ultima_revision (fecha), actualizado_por, actualizado_en |
| `sesion` | token (aleatorio, 32 bytes), usuario_id, creada_en, ultima_actividad, cerrada |
| `registro_actividad` | id, usuario_id (nulo), accion, detalle (JSON), fecha_hora. Guarda inicios de sesión, intentos fallidos, accesos rechazados (403), cambios de usuarios, productos y parámetros, y descargas de reportes |

`variacion_stock` permite reconstruir el stock sumando movimientos:

- entrada: `+cantidad`
- uso y baja: `-cantidad`
- ajuste: `cantidad_corregida - cantidad_original` si el original es una entrada, y `-(cantidad_corregida - cantidad_original)` si es un uso o una baja

Invariante que debe tener una prueba: `lote.stock == SUM(movimiento.variacion_stock)` para cada lote (RNF-01, comprobación de integridad).

## Reglas de negocio por requisito

**RF-04 Autenticar.** Login con `nombreUsuario` y `contrasena`, o con `idTarjeta`. Usuario inactivo → rechazo. 5 intentos fallidos seguidos → bloqueo de 15 min. Mensaje único "Usuario o contraseña incorrectos", sin decir cuál falló. La sesión expira tras 15 min sin actividad: cada solicitud válida actualiza `ultima_actividad`. Token en cookie `HttpOnly`, `SameSite=Lax` y `Secure` (configurable: desactivado en desarrollo local por HTTP). En el prototipo, la tarjeta se simula con un código de barras asignado a cada usuario de prueba.

**RF-05 Roles.**

| Función | TENS | TM | Jefatura |
|---|---|---|---|
| Entradas, salidas, ajustes y catálogo | insumos | reactivos | no |
| Alertas (ver y marcar revisada) | de insumos | de reactivos | todas |
| Inventario | sí | sí | sí |
| Historial (trazabilidad), reportes, configuración y usuarios | no | no | sí |

Todo rechazo responde 403 y queda en `registro_actividad`.

**RF-01 Entrada.** Recibe código de barras, lote, fecha de vencimiento, cantidad, documento de respaldo e `idCliente`.

- Validaciones:
  - Cantidad entera > 0.
  - Vencimiento > hoy; si es pasado, responder `LOTE_VENCIDO`.
  - Documento de respaldo no vacío.
  - El producto existe y está activo; si no existe, 404 `PRODUCTO_NO_ENCONTRADO`.
  - El tipo del producto corresponde al rol.
- Si el lote no existe para ese producto, se crea. Si existe con otra fecha de vencimiento, responder 409 `VENCIMIENTO_DISTINTO`.
- Si el vencimiento cae dentro del plazo de aviso, se registra igual, con una advertencia en `advertencias`.
- Respuesta: id del movimiento, producto, lote, stock del lote, usuario, fecha y hora, y advertencias.

**RF-02 Salida.** Tipo `uso` (por defecto) o `baja`.

- Uso: solo lotes no vencidos con stock. Si el lote está vencido, responder 409 `LOTE_VENCIDO` ("El lote está vencido. Regístrelo como baja.").
- Baja: cualquier lote con stock, con motivo obligatorio (`vencido`, `danado`, `otro`) y comentario opcional.
- La cantidad no puede superar el stock del lote; si lo supera, responder 409 `STOCK_INSUFICIENTE`, con el stock disponible.
- Si el lote elegido no es el de vencimiento más próximo, se registra con una advertencia.
- Hay que exponer un endpoint que devuelva los lotes de un producto, indicando cuál es el sugerido (FEFO: el primero que vence).

**RF-12 Ajuste.** Sobre un movimiento existente que no sea un ajuste y que no tenga un ajuste previo (si ya lo tiene, responder 409 `MOVIMIENTO_YA_AJUSTADO`).

- Recibe la cantidad corregida (≥ 0) y un motivo (mínimo 10 caracteres).
- Rechazar si el stock del lote quedaría negativo.
- Solo puede ajustar quien tenga permiso sobre el tipo del producto.

**RF-03 Alertas.**

- Stock disponible de un producto = suma del stock de sus lotes **no vencidos**.
- Stock bajo: si `stock_minimo` no es nulo y disponible ≤ mínimo. Se cierra sola cuando disponible > mínimo.
- Días restantes = fecha de vencimiento − hoy, por cada lote con stock:
  - Si 0 < días ≤ plazo de aviso → `proximo_vencimiento`.
  - Si días ≤ 0 → `vencido`: se actualiza la alerta existente del lote a ese tipo.
- Las alertas de vencimiento se cierran cuando el lote queda en stock 0.
- Nunca hay dos alertas activas para la misma condición (mismo tipo, producto y lote).
- Se recalculan después de cada movimiento y de cada cambio de configuración, dentro del mismo servicio, y en la revisión diaria.
- Un error al recalcular alertas se registra en el log y **no revierte** el movimiento: recalcular en una transacción separada, después del commit.
- Marcar como revisada guarda quién y cuándo, pero no cierra la alerta.
- Las alertas no se eliminan.

**Revisión diaria (`jobs.py`).** Se ejecuta a la `hora_revision` con APScheduler. Al arrancar la app, si `ultima_revision` < hoy y ya pasó la hora, se ejecuta de inmediato (recuperación tras una caída).

**RF-06 Catálogo.**

- TENS y TM crean y editan productos de su tipo. El tipo se asigna según el rol y no se envía.
- Validaciones: código de barras único (409 `CODIGO_DUPLICADO`, devolviendo el producto existente) y nombre obligatorio de máximo 120 caracteres.
- Los productos nuevos quedan con `stock_minimo` nulo, pendientes de configurar.
- No se puede desactivar un producto que tenga stock.

**RF-07 Usuarios (jefatura).**

- Crear, editar y desactivar. La contraseña inicial tiene mínimo 8 caracteres.
- Validaciones: nombre de usuario e id de tarjeta únicos.
- No se puede desactivar ni cambiar el rol del único usuario jefatura activo.

**RF-08 Inventario.**

- Búsqueda por nombre o código (mínimo 2 caracteres), filtro por tipo y por estado, orden por columna y paginación de 20 en 20, con el total de resultados.
- Estado de un producto, por prioridad:
  1. `vencido`, si algún lote con stock venció.
  2. `por_vencer`, si algún lote vence dentro del plazo.
  3. `stock_bajo`, si disponible ≤ mínimo.
  4. `disponible`, en los demás casos.
- Solo muestra productos activos.

**RF-09 Historial (jefatura).**

- Filtros: producto o lote, período, funcionario y tipo de movimiento. Período inválido (desde > hasta) → 400.
- Orden cronológico, paginado de 20 en 20, con el stock del lote después de cada movimiento (suma acumulada de `variacion_stock`).

**RF-10 Reportes (jefatura).**

- Recibe un período obligatorio y filtros opcionales: tipo de producto, producto y funcionario.
- Por producto: entradas, usos, bajas y consumo.
  - Consumo = Σ usos + Σ ajustes sobre usos.
  - Pérdidas = Σ bajas.
- Indicadores generales: movimientos registrados, productos bajo el mínimo y unidades dadas de baja.
- `formato=json`: el reporte en pantalla. `pdf` o `xlsx`: el archivo `Reporte_consumo_[desde]_[hasta]`, con un encabezado que indica el período, los filtros, la fecha de generación y el usuario.
- Cada descarga queda en `registro_actividad`.

**RF-11 Configuración (jefatura).**

- Stock mínimo por producto (≥ 0), plazo de aviso (1 a 180) y hora de revisión.
- Devuelve también la lista de productos pendientes de configurar.
- Al guardar se recalculan las alertas.

**Idempotencia (interfaces 5.5).** Toda solicitud que crea un movimiento trae `idCliente` (UUID generado en el navegador). Si ya existe un movimiento con ese `idCliente`, se devuelve el existente con 200 y no se crea otro.

## API

**Las rutas, los parámetros, los cuerpos de solicitud y respuesta, y los códigos de error están en `../docs/api.md`.** Impleméntalos tal cual: mismos nombres de campos, mismos códigos HTTP y mismos códigos de error. Si te parece que falta algo o hay un error en el contrato, no lo cambies: avísame para acordarlo con el frontend.

Base `/api`. JSON UTF-8 con **nombres en español y camelCase** (`fechaVencimiento`, `documentoRespaldo`). En Pydantic, usa `alias_generator=to_camel` y `populate_by_name=True`; en Python se escribe en `snake_case`. Las fechas van en ISO 8601 (`aaaa-mm-dd`) y las fechas con hora, con zona horaria de Chile.

Un router por recurso, en el mismo orden que el contrato: `auth`, `productos`, `movimientos`, `inventario`, `alertas`, `reportes`, `configuracion` y `usuarios`.

### Errores

Todas las respuestas de error tienen este formato (catálogo completo de códigos en la sección 1.6 de `../docs/api.md`):

```json
{ "error": "STOCK_INSUFICIENTE", "mensaje": "La cantidad supera el stock del lote (8 unidades disponibles).", "campo": "cantidad" }
```

`campo` es opcional. Los mensajes van en español simple, dicen qué hacer y nunca muestran detalles técnicos. Usa una excepción de dominio (`ErrorNegocio(codigo, mensaje, status, campo=None)`) y un manejador global. Los errores de validación de Pydantic también se convierten a este formato (400 `DATO_INVALIDO`). Un error inesperado responde 500 `ERROR_INTERNO` y se registra completo en el log.

| Código HTTP | Uso |
|---|---|
| 400 | Dato inválido |
| 401 | Sin sesión, sesión expirada o credenciales incorrectas |
| 403 | Rol o tipo de producto sin permiso: "No tiene permiso para realizar esta acción." |
| 404 | No existe |
| 409 | Stock insuficiente, código duplicado, lote vencido, movimiento ya ajustado o vencimiento distinto |
| 423 | Cuenta bloqueada, con los minutos restantes |

## Pruebas

Cada RF necesita pruebas del flujo normal **y de cada fila de su tabla de excepciones** en el SRS. Estas son obligatorias, porque alimentan los indicadores del Anexo B:

- **IND-01:**
  - Cada endpoint protegido rechaza: sin sesión, sesión expirada, rol incorrecto y producto de otro tipo.
  - No existe forma de editar o borrar un movimiento.
  - La contraseña se guarda con argon2.
  - Cada movimiento tiene usuario y fecha.
  - Se cumple la invariante de stock.
- **IND-02:**
  - Un error a mitad de una entrada o salida no deja cambios (simula la falla con un `monkeypatch`).
  - Un `idCliente` repetido no duplica el movimiento.
  - Dos salidas concurrentes sobre el mismo lote no dejan stock negativo.
- **IND-03:** script aparte en `tests/carga/` con k6 o Locust: 10 usuarios simultáneos y P95 ≤ 2 s en entrada, salida, consulta de inventario y consulta con filtros. No forma parte de `pytest`.

Usa fixtures para crear un usuario de cada rol y un cliente con sesión iniciada. Fija la fecha con un reloj inyectable (`services/reloj.py`) para probar vencimientos sin depender del día real.

## Datos de prueba (`seed.py`)

Debe ser idempotente:

- Tres usuarios, con contraseña `hemostock123` y un id de tarjeta simulado cada uno: `tens1` (TENS), `tm1` (TM) y `jefatura1` (jefatura).
- Unos 10 insumos y 10 reactivos con nombres genéricos (por ejemplo, "Guantes de nitrilo M", "Reactivo anti-A", "Tarjetas de gel").
- Lotes que cubran todos los estados: disponible, stock bajo, por vencer y vencido.
- Un producto sin stock mínimo.
- Varios meses de movimientos, para probar los reportes.

No uses nombres de funcionarios reales.

## Orden de trabajo

Trabaja una fase a la vez. Al terminar cada fase, todas las pruebas deben pasar; muéstrame un resumen y espera mi confirmación antes de seguir.

1. Base: proyecto, Docker Compose, configuración, modelos, migración inicial, manejo de errores, `seed.py`.
2. RF-04 y RF-05: login, sesiones, bloqueo y dependencias de rol.
3. RF-06 y RF-01: catálogo y entradas, con idempotencia.
4. RF-02 y RF-12: salidas, bajas y ajustes, con bloqueo de fila.
5. RF-03: alertas y revisión diaria.
6. RF-08 y RF-09: inventario e historial.
7. RF-10: reportes en JSON, PDF y Excel.
8. RF-11 y RF-07: configuración y usuarios.
9. Prueba de carga (IND-03) y revisión de que la documentación OpenAPI (`/docs`) coincide con `../docs/api.md`.

## Fuera del alcance de esta etapa

- El frontend: se hará después en React, a partir de los mockups de Figma (`../docs/`). Habilita CORS solo para `http://localhost:5173`.
- HTTPS y TLS: en producción los resuelve un proxy inverso (Caddy o nginx). En desarrollo se usa HTTP.
- Integraciones con sistemas del hospital (no existen en el alcance).
- GS1 DataMatrix (RF-01.1 es opcional): deja el lector de códigos aislado en una función para poder agregarlo después.
- Respaldos horarios: se documentan en el README con un ejemplo de `pg_dump` en cron, pero no se programan en la app.

## Estilo

- Tipos en todas las funciones. `ruff` como linter y formateador.
- Nombres del dominio en español (`registrar_entrada`, `stock_disponible`); nombres técnicos genéricos, como `get_db`, pueden quedar en inglés.
- Los routers solo reciben, validan y llaman al servicio. La lógica vive en `services/`.
- Commits pequeños, uno por funcionalidad, con mensaje en español que cite el RF (por ejemplo, `RF-02: bloquear uso de lote vencido`).
- No agregues dependencias nuevas sin decírmelo.