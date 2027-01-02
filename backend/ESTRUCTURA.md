# HemoStock Backend — Estructura y comandos

## Comandos

### Levantar la base de datos
```bash
# Desde HemoStock/ (raíz del repo)
docker compose up -d db
```

### Instalar dependencias
```bash
# Desde backend/
pip install -r requirements.txt
```

### Migraciones
```bash
# Desde backend/
alembic revision --autogenerate -m "descripción del cambio"   # genera el archivo de migración
alembic upgrade head                                           # aplica todas las migraciones pendientes
alembic downgrade -1                                           # revierte la última migración
```

### Datos de prueba
```bash
# Desde backend/
python -m app.seed          # carga los datos (se puede ejecutar varias veces sin duplicar)
```

### Correr la API
```bash
# Desde backend/
uvicorn app.main:app --reload
# API en http://localhost:8000
# Documentación interactiva en http://localhost:8000/docs
```

### Pruebas
```bash
# Desde backend/
pytest                              # todas las pruebas
pytest tests/test_base.py -v        # solo un archivo, con detalle
pytest -x                           # detiene al primer fallo
```

### Lint y formato
```bash
# Desde backend/
ruff check .          # muestra errores de estilo
ruff format .         # formatea el código
ruff check --fix .    # corrige los errores automáticamente
```

---

## Estructura del proyecto

```
HemoStock/                          ← raíz del repositorio
├── docker-compose.yml              ← levanta PostgreSQL 16
├── docker/
│   └── init-db.sh                  ← crea hemostock_test al iniciar el contenedor
├── .gitignore
├── docs/
│   ├── api.md                      ← contrato de la API (fuente de verdad)
│   └── *.pdf                       ← SRS y especificación de interfaces
└── backend/
    ├── ESTRUCTURA.md               ← este archivo
    ├── requirements.txt
    ├── .env.example
    ├── .env                        ← no se sube al repo
    ├── pytest.ini
    ├── alembic.ini
    ├── alembic/
    │   ├── env.py                  ← conecta Alembic con los modelos
    │   ├── script.py.mako          ← plantilla para los archivos de migración
    │   └── versions/
    │       └── 2026_12_30_..._tablas_iniciales.py
    ├── app/
    │   ├── main.py                 ← crea la app, registra routers y errores
    │   ├── config.py               ← lee variables del .env
    │   ├── db.py                   ← conexión a PostgreSQL y get_db
    │   ├── base.py                 ← Base compartida por todos los modelos
    │   ├── errors.py               ← ErrorNegocio y manejadores globales
    │   ├── security.py             ← hash argon2 (+ dependencias de sesión en RF-04)
    │   ├── jobs.py                 ← revisión diaria de alertas (RF-03)
    │   ├── seed.py                 ← datos de prueba (idempotente)
    │   └── modules/
    │       ├── auth/
    │       │   ├── auth_router.py
    │       │   ├── auth_schema.py
    │       │   └── auth_service.py
    │       ├── usuario/
    │       │   ├── usuario_model.py
    │       │   ├── usuario_router.py
    │       │   ├── usuario_schema.py
    │       │   └── usuario_service.py
    │       ├── producto/
    │       │   ├── producto_model.py
    │       │   ├── producto_router.py
    │       │   ├── producto_schema.py
    │       │   └── producto_service.py
    │       ├── lote/
    │       │   ├── lote_model.py
    │       │   ├── lote_schema.py
    │       │   └── lote_service.py
    │       ├── movimiento/
    │       │   ├── movimiento_model.py
    │       │   ├── movimiento_router.py
    │       │   ├── movimiento_schema.py
    │       │   └── movimiento_service.py
    │       ├── inventario/           ← sin modelo propio
    │       │   ├── inventario_router.py
    │       │   ├── inventario_schema.py
    │       │   └── inventario_service.py
    │       ├── alerta/
    │       │   ├── alerta_model.py
    │       │   ├── alerta_router.py
    │       │   ├── alerta_schema.py
    │       │   └── alerta_service.py
    │       ├── configuracion/
    │       │   ├── configuracion_model.py
    │       │   ├── configuracion_router.py
    │       │   ├── configuracion_schema.py
    │       │   └── configuracion_service.py
    │       ├── reporte/              ← sin modelo propio
    │       │   ├── reporte_router.py
    │       │   ├── reporte_schema.py
    │       │   └── reporte_service.py
    │       ├── sesion/               ← sin router propio
    │       │   └── sesion_model.py
    │       └── registro_actividad/   ← sin router propio
    │           └── registro_actividad_model.py
    └── tests/
        ├── conftest.py               ← base de prueba y fixture db
        └── test_base.py              ← conexión, argon2, invariante de stock
```

---

## Archivos por carpeta

### Raíz del repo (`HemoStock/`)

| Archivo | Para qué sirve |
|---|---|
| `docker-compose.yml` | Define el servicio `db` (PostgreSQL 16). Con `docker compose up -d db` levanta la base de datos en tu máquina sin instalar Postgres manualmente. |
| `docker/init-db.sh` | Script que PostgreSQL ejecuta la primera vez que arranca el contenedor. Crea la base `hemostock_test` que usan las pruebas. |
| `.gitignore` | Le dice a Git qué no subir al repo: `.env`, `__pycache__`, backups de BD, `node_modules`. |

---

### `backend/` (configuración del proyecto)

| Archivo | Para qué sirve |
|---|---|
| `requirements.txt` | Lista todas las librerías Python necesarias. Con `pip install -r requirements.txt` las instala todas de una vez. |
| `.env.example` | Plantilla de variables de entorno que **sí se sube al repo**. La persona que clone el proyecto sabe qué variables necesita configurar. |
| `.env` | Las variables reales con contraseñas y URLs. **No se sube al repo** (está en `.gitignore`). La app las lee al arrancar. |
| `pytest.ini` | Configuración de pytest: le dice dónde buscar las pruebas (`tests/`). |
| `alembic.ini` | Configuración de Alembic: le dice dónde están los scripts de migración (`alembic/`). |

---

### `backend/alembic/` (migraciones de BD)

| Archivo | Para qué sirve |
|---|---|
| `env.py` | El cerebro de Alembic. Conecta con la BD, importa todos los modelos y le dice a Alembic qué tablas debe crear o modificar cuando generas una migración. |
| `script.py.mako` | Plantilla para los archivos de migración que Alembic genera automáticamente. Define el formato de cada archivo que aparece en `versions/`. |
| `versions/` | Carpeta donde Alembic deposita los archivos de migración generados. Cada archivo describe cómo pasar de una versión de la BD a la siguiente (y cómo revertir). |

---

### `backend/app/` (infraestructura compartida)

| Archivo | Para qué sirve |
|---|---|
| `main.py` | Punto de entrada de la API. Crea la app FastAPI, registra los 8 routers, configura CORS para el frontend (`localhost:5173`) y conecta los manejadores de errores. |
| `config.py` | Lee las variables del `.env` y las expone como un objeto `settings`. El resto de la app importa `settings` en lugar de leer `os.environ` directamente. |
| `db.py` | Crea la conexión a PostgreSQL y la función `get_db` que FastAPI inyecta en cada endpoint para entregarle una sesión de BD. |
| `base.py` | Define la clase `Base` de SQLAlchemy. Todos los modelos heredan de ella, lo que permite a Alembic descubrir las tablas automáticamente al generar migraciones. |
| `errors.py` | Define `ErrorNegocio` (la excepción que lanzan los servicios) y los tres manejadores globales de error. Los tres devuelven siempre el formato del contrato: `{"error": "CODIGO", "mensaje": "...", "campo": "..."}`. |
| `security.py` | Funciones de contraseñas con argon2: `hashear_contrasena` (crear usuarios) y `verificar_contrasena` (login). Las dependencias de sesión y rol se agregan en RF-04. |
| `jobs.py` | Stub para el job de APScheduler que revisará vencimientos y alertas diariamente. Se implementa en RF-03. |
| `seed.py` | Carga datos de prueba: 3 usuarios, 12 insumos, 12 reactivos (uno agotado y uno desactivado de cada tipo), lotes en los 4 estados posibles y combinados, y 6 meses de entradas, usos, bajas y ajustes, con sus alertas. Es idempotente: si ya existen los datos, no los duplica. |

---

### `backend/app/modules/<modulo>/` (uno por entidad)

Cada módulo tiene hasta 4 archivos con un rol fijo:

| Archivo | Para qué sirve |
|---|---|
| `*_model.py` | Modelo SQLAlchemy: define la **tabla en la BD** con columnas, tipos, índices y restricciones (`CHECK`, `UNIQUE`, claves foráneas). Es lo que Alembic lee para generar la migración. |
| `*_schema.py` | Modelos Pydantic: definen qué datos **entran y salen** de la API (cuerpo del request, respuesta). Validan y serializan automáticamente. Se completan fase a fase. |
| `*_service.py` | Lógica de negocio: aquí viven las reglas del SRS (validar stock, calcular variación, verificar permisos de tipo). Los routers solo llaman funciones de aquí, nunca tienen lógica propia. |
| `*_router.py` | Controlador FastAPI: define los endpoints (`@router.get`, `@router.post`), recibe la request, llama al servicio y devuelve la respuesta. No tiene lógica propia. |

#### Módulos y sus tablas

| Módulo | Tabla propia | Endpoints |
|---|---|---|
| `auth` | No (usa `usuario` y `sesion`) | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` |
| `usuario` | `usuario` | `GET/POST/PUT /usuarios` |
| `producto` | `producto` | `GET/POST/PUT /productos`, `GET /productos/{id}/lotes` |
| `lote` | `lote` | (sin router; los endpoints de lotes van en `producto_router.py`) |
| `movimiento` | `movimiento` | `POST /movimientos/entradas`, `POST /movimientos/salidas`, `POST /movimientos/{id}/ajustes`, `GET /movimientos`, `GET /movimientos/recientes` |
| `inventario` | No (consulta `producto` + `lote`) | `GET /inventario` |
| `alerta` | `alerta` | `GET /alertas`, `PATCH /alertas/{id}/revisada` |
| `configuracion` | `configuracion` | `GET/PUT /configuracion`, `PUT /productos/{id}/stock-minimo` |
| `reporte` | No (consulta `movimiento` + `producto`) | `GET /reportes/consumo` |
| `sesion` | `sesion` | (sin router; la usa `security.py` internamente) |
| `registro_actividad` | `registro_actividad` | (sin router; los servicios la llaman para auditoría) |

---

### `backend/tests/`

| Archivo | Para qué sirve |
|---|---|
| `conftest.py` | Configuración de pytest: crea el engine de prueba apuntando a `hemostock_test`, crea todas las tablas antes de los tests y hace rollback entre cada test para que sean independientes entre sí. |
| `test_base.py` | Pruebas de la Fase 1: conexión a la BD, que argon2 hashea correctamente, y que la **invariante de stock** se cumple (`lote.stock == SUM(variacion_stock)` para cada lote). |

---

## Variables de entorno (`.env`)

| Variable | Descripción | Ejemplo |
|---|---|---|
| `DATABASE_URL` | Conexión a la BD principal | `postgresql://hemostock:hemostock@localhost:5432/hemostock` |
| `TEST_DATABASE_URL` | Conexión a la BD de pruebas | `postgresql://hemostock:hemostock@localhost:5432/hemostock_test` |
| `SECRET_KEY` | Clave para firmar las cookies de sesión | Cadena aleatoria larga |
| `COOKIE_SECURE` | `true` en producción (HTTPS), `false` en desarrollo | `false` |
