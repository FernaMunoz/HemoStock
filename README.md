<p align="center">
  <img src="frontend/public/logo-hemostock.png" alt="Logo de HemoStock" width="260">
</p>

# HemoStock

Sistema web de inventario de insumos y reactivos para el Servicio de Medicina Transfusional del Hospital de Puerto Montt. Registro de entradas y salidas con código de barras, control de lotes y vencimientos, alertas de stock bajo y trazabilidad. Prototipo del curso de Ingeniería de Requerimientos.

## Estado de los requisitos

Última revisión: 02/01/2027, sobre la rama `frontend/pantalla-productos`. Los requisitos están definidos en el SRS (`docs/`).

| Símbolo | Significado |
|---|---|
| ✅ | Cumplido y comprobado |
| 🟡 | Cumplido en parte: se indica qué falta |
| ⬜ | Sin comprobar |

**Los 12 requisitos funcionales tienen su backend y su pantalla.** Falta revisar y unir las ramas, probar con un lector físico y medir los requisitos no funcionales. La columna «Backend» indica si la API cumple el requisito. RF-02, RF-03, RF-04, RF-06, RF-07, RF-08, RF-09, RF-10 y RF-12 usan la versión 1.1 de `docs/api.md`, que aún es una propuesta pendiente de aprobación.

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
| RNF-01 | Seguridad de la información (IND-01) | 🟡 | Pruebas automáticas: rechazo de accesos sin permiso, contraseñas con argon2, movimientos sin edición ni borrado y registro de actividad | Medir IND-01 completo (al menos 30 casos) y TLS 1.2 con testssl.sh |
| RNF-02 | Fiabilidad (IND-02) | 🟡 | `test_sesiones_reales.py`, con 8 solicitudes simultáneas: no se pierde stock, no se duplica y no queda negativo. `test_entradas.py`: reversión ante un fallo | Llegar a 20 casos de fallos, respaldos cada hora y 3 simulacros de restauración |
| RNF-03 | Eficiencia de desempeño (IND-03) | ⬜ | Hay un script de carga (`backend/tests/carga/locustfile.py`), sin resultados registrados | Ejecutarlo con 10 usuarios y un año de datos, y medir en el navegador |
| RNF-04 | Volumen de datos y reportes | ⬜ | — | Cargar 5 años de movimientos y medir los reportes de un mes (10 s) y de un año (30 s) |
| RNF-05 | Disponibilidad | ⬜ | — | Solo se puede medir con el sistema desplegado, durante un mes |
| RNF-06 | Mantenibilidad | 🟡 | Revisión del código: módulos separados, control de versiones y API documentada en `/docs` | Que los usuarios hagan cambios sin ayuda técnica y el registro mensual de respaldos |
| RNF-07 | Portabilidad | 🟡 | Revisión del código: la conexión y las claves se leen de variables de entorno | Probar en 2 navegadores, 2 sistemas operativos y un segundo servidor |

### Repetir las pruebas

Última ejecución: **282 pruebas del backend y 186 del frontend aprobadas, 0 fallidas** (02/01/2027, Python 3.13, Node 22, Windows 11).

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

Las instrucciones completas están en `backend/ESTRUCTURA.md` y `frontend/CLAUDE.md`.
