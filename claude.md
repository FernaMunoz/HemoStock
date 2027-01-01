# HemoStock

Sistema web de inventario de insumos y reactivos del Servicio de Medicina Transfusional del Hospital de Puerto Montt (HPM). Es el prototipo del curso de Ingeniería de Requerimientos, desarrollado por Fernanda Muñoz (backend) y Valentina Huenchuñir (frontend).

El sistema reemplaza el registro en papel y en Excel. Permite:

- Registrar entradas y salidas (uso o baja) con lector de código de barras.
- Controlar los lotes y sus vencimientos.
- Generar alertas de stock bajo y de vencimiento.
- Consultar el historial de cada movimiento, con su funcionario responsable.
- Generar reportes de consumo para el pedido mensual.

## Estructura del repositorio

```
CLAUDE.md          ← este archivo: reglas comunes
README.md
docs/              ← especificación (solo lectura, salvo api.md)
  SRS_HemoStock.pdf
  Especificacion_interfaces_HemoStock.pdf
  api.md           ← contrato de la API (acordado entre ambas)
backend/           ← FastAPI + PostgreSQL · ver backend/CLAUDE.md
frontend/          ← React · ver frontend/CLAUDE.md
docker-compose.yml
```

Cada carpeta tiene su propio `CLAUDE.md`, con el stack, los comandos y las reglas de esa parte. Este archivo contiene solo lo que comparten.

**Trabaja solo en la carpeta de la tarea que te pidieron.** Si una tarea del frontend necesita un cambio en el backend, o al revés, no lo hagas: avísame qué habría que cambiar, para coordinarlo con mi compañera.

## Fuente de verdad

1. `docs/SRS_HemoStock.pdf`: requisitos funcionales (RF-01 a RF-12), no funcionales (RNF-01 a RNF-07), casos de uso y modelo de datos (sección 3.2.13).
2. `docs/Especificacion_interfaces_HemoStock.pdf`: diseño visual, navegación, mensajes, rutas de la API, formato de errores y seguridad.
3. `docs/api.md`: el contrato exacto de cada ruta (solicitud, respuesta y errores). **El frontend y el backend deben respetarlo al pie de la letra.**

Si el código o una instrucción contradice estos documentos, avísame antes de seguir. No resuelvas la contradicción por tu cuenta.

Cualquier cambio en `docs/api.md` se hace en un pull request propio y lo aprueban las dos, porque afecta a ambas partes.

## Actores y roles

| Rol | Código | Trabaja con | Puede |
|---|---|---|---|
| TENS | `tens` | Insumos | Registrar entradas, salidas y ajustes; mantener el catálogo; ver alertas de insumos; consultar el inventario |
| Tecnólogo médico | `tm` | Reactivos | Lo mismo que el TENS, pero con reactivos |
| Jefatura | `jefatura` | Todo | Ver todas las alertas, el inventario, la trazabilidad y los reportes; configurar alertas y usuarios. No registra movimientos |

## Convenciones comunes

- **Idioma:** el dominio, los mensajes al usuario y los commits van en español. Los mensajes al usuario usan lenguaje simple, explican qué pasó y qué hacer, y nunca muestran códigos técnicos.
- **API:** JSON con campos en español y en camelCase (`fechaVencimiento`, `documentoRespaldo`).
- **Fechas y horas:**
  - En la API van en ISO 8601 (`aaaa-mm-dd`), con la zona horaria `America/Santiago`.
  - En pantalla se muestran como `dd/mm/aaaa`, y las horas en formato de 24 horas.
- **Cantidades:** siempre números enteros.
- **Errores:** `{ "error": "CODIGO", "mensaje": "texto para el usuario", "campo": "opcional" }`. El frontend muestra el `mensaje` tal como viene.
- **Datos personales:** no se guardan datos de pacientes. Usa siempre nombres de prueba, nunca de funcionarios reales.
- **Usuarios de prueba:**
  - `tens1`, `tm1` y `jefatura1`, con la contraseña `hemostock123`.
  - Cada uno tiene una tarjeta simulada con un código de barras.

## Flujo de trabajo con Git

- `main` siempre debe funcionar. Nunca hagas commit directo en `main`.
- Usa una rama por tarea, con el nombre `backend/rf-01-entradas` o `frontend/pantalla-entrada`.
- Cada tarea entra por pull request, y la otra integrante lo revisa.
- Los commits son pequeños y citan el requisito, por ejemplo `RF-02: bloquear uso de lote vencido` o `UI: pantalla de registro de salida (RF-02)`.
- Cada pull request indica qué RF o pantalla cubre y cómo se probó.
- No subas archivos `.env`, contraseñas, respaldos de la base de datos ni la carpeta `node_modules`.

## Cómo levantar todo

```bash
docker compose up -d db        # base de datos PostgreSQL
# backend: ver backend/CLAUDE.md  → API en http://localhost:8000 (documentación en /docs)
# frontend: ver frontend/CLAUDE.md → app en http://localhost:5173
```

Mantén esta sección al día si cambian los comandos o los puertos.

## Antes de dar una tarea por terminada

- Las pruebas de la carpeta en que trabajaste pasan.
- Lo que hiciste coincide con `docs/api.md` y con el RF correspondiente, incluida su tabla de excepciones.
- Me das un resumen corto con lo que cambió, qué falta y si hay algo que coordinar con la otra parte.
