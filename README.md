<p align="center">
  <img src="frontend/public/logo-hemostock.png" alt="Logo de HemoStock" width="260">
</p>

# HemoStock

Sistema web de inventario de insumos y reactivos para el Servicio de Medicina Transfusional del Hospital de Puerto Montt. Registro de entradas y salidas con código de barras, control de lotes y vencimientos, alertas de stock bajo y trazabilidad. Prototipo del curso de Ingeniería de Requerimientos.

## Estado de los requisitos

Última revisión: 02/01/2027, sobre la rama `frontend/final`. Los requisitos están definidos en el SRS (`docs/`).

| Símbolo | Significado |
|---|---|
| ✅ | Cumplido y comprobado |
| 🟡 | Cumplido en parte: se indica qué falta |
| ⬜ | Sin comprobar |

**Los 12 requisitos funcionales tienen su backend y su pantalla.** Falta revisar y unir las ramas y probar con un lector físico. De los no funcionales, RNF-02, RNF-03 y RNF-04 cumplen en el computador de desarrollo; los demás dependen de un servidor o de usuarios reales. La columna «Backend» indica si la API cumple el requisito. RF-02, RF-03, RF-04, RF-06, RF-07, RF-08, RF-09, RF-10 y RF-12 usan la versión 1.1 de `docs/api.md`, que aún es una propuesta pendiente de aprobación.

### Requisitos funcionales

Todos se comprobaron con pruebas automáticas (pytest) contra PostgreSQL 16. Los archivos están en `backend/tests/`. Además, `test_revision_srs.py` cubre las diferencias encontradas al comparar cada tabla de excepciones del SRS con la API. `test_srs.py` recorre los 12 RF en orden y sirve como revisión antes de cada entrega: `pytest tests/test_srs.py -v`, desde `backend/`.

| ID | Requisito | Backend | Frontend | Cómo se comprobó | Qué falta en el backend |
|---|---|---|---|---|---|
| RF-01 | Registrar entrada de productos | ✅ | ✅ | `test_entradas.py`, `test_sesiones_reales.py`: flujo normal, excepciones, reversión ante fallos y entradas simultáneas. Frontend: `entrada.test.tsx`, y en Edge contra la API real con un lector simulado; falta probar con un lector físico | — |
| RF-02 | Registrar salida (uso o baja) | ✅ | ✅ | `test_salidas.py`, `test_sesiones_reales.py`: uso, baja, lote vencido, stock insuficiente y salidas simultáneas. `test_contrato_1_1.py`: comentario de la baja. Frontend: `salida.test.tsx`, y en Edge contra la API real con un lector simulado; falta probar con un lector físico | — |
| RF-03 | Generar alertas de stock y vencimiento | ✅ | ✅ | `test_alertas.py`, `test_correcciones.py`: creación, cierre, filtro por rol, marcar como revisada y lote que vence hoy. `test_contrato_1_1.py`: filtro por tipo de producto. `test_sesiones_reales.py`: revisión diaria tras una caída. Frontend: `alertas.test.tsx`, y en Edge contra la API real. | — |
| RF-04 | Autenticar funcionarios | ✅ | ✅ | `test_auth.py`, `test_sesiones_reales.py`: contraseña, tarjeta simulada, bloqueo tras 5 intentos, expiración a los 15 minutos y consultas automáticas que no renuevan la sesión. Frontend: `ingreso.test.tsx`, y a mano en Edge contra la API real | — |
| RF-05 | Restringir funciones según el rol | ✅ | ✅ | Pruebas de rechazo por rol y por tipo de producto en cada módulo; `test_sesiones_reales.py` comprueba que los rechazos queden registrados. Frontend: `ingreso.test.tsx` revisa el menú y las direcciones de otro rol, y las pruebas de cada pantalla, su acceso | — |
| RF-06 | Registrar y editar productos | ✅ | ✅ | `test_productos.py`, `test_correcciones.py`, `test_contrato_1_1.py`: crear, editar, desactivar, reactivar y código duplicado. Frontend: `entrada.test.tsx`, registro de un producto nuevo; `catalogo.test.tsx`, editar, desactivar y reactivar; y en Edge contra la API real | — |
| RF-07 | Gestionar cuentas de usuario | ✅ | ✅ | `test_usuarios.py`, `test_correcciones.py`: crear, editar, desactivar, duplicados y única jefatura. Frontend: `usuarios.test.tsx`, y en Edge contra la API real | — |
| RF-08 | Consultar el inventario | ✅ | ✅ | `test_inventario.py`, `test_contrato_1_1.py`: búsqueda por nombre, código y lote, filtro por vencimiento, todos los estados y orden. Frontend: `inventario.test.tsx`, y en Edge contra la API real con un lector simulado | — |
| RF-09 | Consultar el historial | ✅ | ✅ | `test_historial.py`, `test_contrato_1_1.py`: filtros, código de lote, período, orden y stock después de cada movimiento. Frontend: `trazabilidad.test.tsx`, y en Edge contra la API real | — |
| RF-10 | Generar reportes | ✅ | ✅ | `test_reportes.py`, `test_correcciones.py`: cálculo del consumo, PDF, Excel y filtros del encabezado. Frontend: `reportes.test.tsx`, y en Edge contra la API real, comparando el consumo con la base de datos y el Excel con la pantalla | — |
| RF-11 | Configurar parámetros de alerta | ✅ | ✅ | `test_configuracion.py`, `test_correcciones.py`: rangos, productos pendientes y cambio de hora sin reiniciar. Frontend: `configuracion.test.tsx`, y en Edge contra la API real | — |
| RF-12 | Registrar ajuste de movimiento | ✅ | ✅ | `test_ajustes.py`, `test_contrato_1_1.py`: entrada, uso, ajuste repetido, motivo, stock negativo e historial del producto. Frontend: `ajustes.test.tsx`, y en Edge contra la API real | — |

### Decisión sobre el RF-08: qué stock se muestra

**Contradicción en el SRS (rev. 2.7).** El RF-08 calcula el stock de un producto sumando todos sus lotes, incluso los vencidos. El RF-03 suma solo los no vencidos.

**Decisión.** El inventario (RF-08) muestra el **stock disponible**, que es la suma de los lotes no vencidos, igual que en el RF-03. Un producto tiene «stock bajo» si ese stock es igual o menor que su mínimo. Los lotes vencidos que aún tienen stock se ven en el detalle del producto, hasta que se dan de baja.

**Justificación.** Un producto vencido no se puede usar, así que contarlo ocultaría un quiebre de stock. Por ejemplo, con un mínimo de 5, 3 frascos vigentes y 10 vencidos:

| Regla | Stock | ¿Avisa stock bajo? |
|---|---|---|
| Sumar todos los lotes | 13 | No, aunque solo quedan 3 utilizables |
| Sumar solo los no vencidos (elegida) | 3 | Sí |

Además, así el inventario y las alertas muestran siempre el mismo valor.

**Pendiente.** Corregir el texto del RF-08 en la próxima revisión del SRS: cambiar «stock total» por «stock disponible» y su fórmula por «Σ stock de cada lote no vencido».

### Otras decisiones donde el SRS no es explícito

- **RF-03, alerta revisada que después vence:** la alerta pasa a «vencido» y vuelve a quedar sin revisar, porque es una situación nueva y más grave. La revisión anterior queda en el registro de actividad.
- **RF-08, columna «lote» de la lista:** un producto puede tener varios lotes, así que se muestra el no vencido que vence primero. Los demás están en el detalle del producto.
- **RF-06, acceso al catálogo:** el menú de la especificación no tiene una opción para él. Los productos se editan, desactivan y reactivan desde su detalle en el inventario; los desactivados se ven con el filtro de estado «Desactivado».
- **RF-12, acceso a los ajustes:** el menú de la especificación no tiene una opción para ellos. Se abren con un enlace desde Registrar entrada, Registrar salida y el detalle de un producto en el inventario.
- **RF-12, cantidad igual a la registrada:** la pantalla no permite un ajuste que no cambia nada, porque cada movimiento se puede corregir una sola vez.
- **RF-08, filtro inicial por tipo:** el SRS indica «todos» por defecto. El inventario abre con el tipo de cada rol (insumos para el TENS, reactivos para el tecnólogo médico y todos para la jefatura), porque es lo que cada uno usa a diario. Todos pueden cambiar el filtro y consultar ambos tipos. Falta actualizarlo en el SRS.

### Decisión sobre los colores

La interfaz usa los colores del logo: azul `#04386d` en el menú y en los botones principales, y rojo `#d12328` solo como acento. La especificación de interfaces propone `#1F2A44` para el menú y azul petróleo `#0E6E83` para los botones, que el SRS también menciona (3.1.1). **Pendiente:** actualizar ambos documentos y los mockups. Los colores de estado no cambian.

### Requisitos no funcionales

| ID | Requisito | Estado | Qué se comprobó y cómo | Qué falta |
|---|---|---|---|---|
| RNF-01 | Seguridad de la información (IND-01) | 🟡 | `test_ind01.py`, 78 pruebas. M1: 66 de 66 accesos no autorizados rechazados. M2: 100 % de los movimientos con responsable, fecha y hora. M3: 9 de 9 intentos de alterar el historial bloqueados. M4: contraseñas con argon2id, con hashes distintos para la misma clave | M5: TLS 1.2 con testssl.sh, en el servidor de despliegue |
| RNF-02 | Fiabilidad (IND-02) | ✅ | `tests/fallos/ind02.py`. M1: 20 de 20 registros interrumpidos sin datos parciales ni duplicados (caída del servidor, de la base, corte de red y doble envío). M2: 3 simulacros con 5 años de datos, restaurados en unos 5 segundos. M3: respaldo automático cada 30 minutos, así que se pierde como máximo cerca de media hora | Repetir los simulacros en el servidor de despliegue y guardar los respaldos en otro equipo |
| RNF-03 | Eficiencia de desempeño (IND-03) | ✅ | `tests/carga/`: 10 usuarios, 5 años de datos y 224 productos. P95 en pantalla (Edge), el peor de 3 mediciones: salida 0,65 s, entrada 0,36 s, inventario 0,28 s y filtros 0,86 s. En el servidor, 0,23 s o menos | Repetirlo en el servidor de despliegue |
| RNF-04 | Volumen de datos y reportes | ✅ | `tests/carga/cargar_5_anios.py`: 124.216 movimientos, con los tiempos del RNF-03. Peor tiempo medido: reporte de un mes, 2,1 s (máximo 10), y de un año, 3,4 s (máximo 30), en pantalla, PDF y Excel | Confirmar con el servicio el supuesto de 65 movimientos al día |
| RNF-05 | Disponibilidad | ⬜ | — | Solo se puede medir con el sistema desplegado, durante un mes |
| RNF-06 | Mantenibilidad | 🟡 | Se creó un producto y un usuario, y se cambió el plazo de aviso, solo desde la aplicación. Módulos separados, control de versiones y API documentada en `/docs` | Que lo hagan usuarios del servicio sin ayuda, y el registro mensual de respaldos y actividad |
| RNF-07 | Portabilidad | 🟡 | Inicio, inventario y registro de una salida en Edge y en Firefox 162. El mismo backend funcionó en Windows y en un contenedor Linux, cambiando solo variables de entorno | Recorrer todas las funciones en ambos navegadores, usar un segundo sistema operativo en los equipos y un segundo servidor |

**Qué se corrigió al medir (02/01/2027)**

- **RNF-01:** `GET /movimientos/recientes` respondía a la jefatura, aunque el contrato solo lo permite a TENS y tecnólogos médicos. Ahora responde 403.
- **RNF-03:** la consulta de inventario superó los 2 segundos con el equipo ocupado, porque leía los lotes producto por producto. Ahora los lee en una sola consulta.

### Cómo probar el sistema

Se necesitan Docker, Python 3.11 o superior y Node 22.

```bash
git fetch
git switch frontend/final
docker compose up -d                 # base de datos y respaldo automático
cd backend
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
python -m app.seed                   # usuarios y productos de prueba
uvicorn app.main:app --host 127.0.0.1
```

En otra terminal:

```bash
cd frontend
npm install
npm run dev                          # http://localhost:5173
```

Usuarios de prueba, todos con la contraseña `hemostock123`:

| Usuario | Rol | Tarjeta simulada |
|---|---|---|
| `tens1` | TENS (insumos) | `TARJ-0002` |
| `tm1` | Tecnólogo médico (reactivos) | `TARJ-0003` |
| `jefatura1` | Jefatura | `TARJ-0001` |

El lector se simula escribiendo el código y presionando Enter. Qué probar:

| N.º | Usuario | Qué hacer | Resultado esperado |
|---|---|---|---|
| 1 | `tens1` | Ingresar con una contraseña incorrecta y luego con la correcta | Avisa el error; después entra |
| 2 | `tens1` | Registrar entrada de `INS-001`, con un lote nuevo y vencimiento futuro | Muestra el resumen y guarda la entrada |
| 3 | `tens1` | Registrar entrada de `REA-003` | La rechaza: es un reactivo |
| 4 | `tens1` | Registrar salida de `INS-001` | Sugiere el lote que vence primero y descuenta el stock |
| 5 | `tens1` | En Registrar salida, abrir «Corregir movimientos» y corregir la salida anterior | Crea un ajuste y corrige el stock |
| 6 | `tens1` | En Inventario, abrir un producto y editar su nombre | La lista muestra el nombre nuevo |
| 7 | `tens1` | Desactivar un producto con stock | No lo permite |
| 8 | `tens1` | En Alertas, marcar una como revisada | Queda revisada y sigue activa |
| 9 | `tm1` | Registrar salida de `REA-003` | La permite: es un reactivo |
| 10 | `jefatura1` | En Trazabilidad, buscar los movimientos anteriores | Aparecen con su funcionario, fecha y hora |
| 11 | `jefatura1` | Generar un reporte del mes y descargarlo en PDF y en Excel | Muestra el consumo y descarga ambos archivos |
| 12 | `jefatura1` | En Configuración, cambiar el plazo de aviso | Las alertas se actualizan |
| 13 | `jefatura1` | En Usuarios, crear uno, ingresar con él y luego desactivarlo | Entra, y después de desactivarlo ya no puede |

### Respaldos

`docker compose up -d` respalda la base cada 30 minutos en la carpeta `respaldos/`, que no se sube a GitHub, y conserva los últimos 7 días. En producción, esa carpeta debe copiarse a otro equipo. `docker compose logs respaldos` muestra el resultado de cada respaldo.

Para restaurar uno, detén la API y ejecuta (**reemplaza toda la base actual**):

```bash
docker compose run --rm respaldos sh /scripts/restaurar.sh /respaldos/hemostock_AAAA-MM-DD_HHMM.dump
```

### Repetir las pruebas

Última ejecución: **360 pruebas del backend y 186 del frontend aprobadas, 0 fallidas** (02/01/2027, Python 3.13, Node 22, Windows 11).

```bash
docker compose up -d db
cd backend
pip install -r requirements.txt
cp .env.example .env
pytest
```

```bash
cd frontend
npm install
npm test
```

Las mediciones de RNF-02, RNF-03 y RNF-04 no forman parte de `pytest`: usan una base de prueba aparte. Cada script de `backend/tests/fallos/` y `backend/tests/carga/` explica cómo ejecutarlo.

Las instrucciones completas están en `backend/ESTRUCTURA.md` y `frontend/CLAUDE.md`.
