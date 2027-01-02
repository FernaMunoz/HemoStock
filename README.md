<p align="center">
  <img src="frontend/public/logo-hemostock.png" alt="Logo de HemoStock" width="260">
</p>

# HemoStock

Sistema web de inventario de insumos y reactivos para el Servicio de Medicina Transfusional del Hospital de Puerto Montt. Registro de entradas y salidas con código de barras, control de lotes y vencimientos, alertas de stock bajo y trazabilidad. Prototipo del curso de Ingeniería de Requerimientos.

## Estado de los requisitos

Última revisión: 02/01/2027, sobre la rama `backend/rf-pendientes`. Los requisitos están definidos en el SRS (`docs/`).

| Símbolo | Significado |
|---|---|
| ✅ | Cumplido y comprobado |
| 🟡 | Cumplido en parte: se indica qué falta |
| ⬜ | Sin comprobar |

**Ningún requisito está completo todavía, porque falta el frontend.** La columna «Backend» indica si la API cumple el requisito. RF-02, RF-03, RF-04, RF-06, RF-07, RF-08, RF-09, RF-10 y RF-12 usan la versión 1.1 de `docs/api.md`, que aún es una propuesta pendiente de aprobación.

### Requisitos funcionales

Todos se comprobaron con pruebas automáticas (pytest) contra PostgreSQL 16. Los archivos están en `backend/tests/`. Además, `test_revision_srs.py` cubre las diferencias encontradas al comparar cada tabla de excepciones del SRS con la API.

**Por aclarar en el SRS:** el RF-08 suma al stock los lotes vencidos y el RF-03 no. La API sigue al RF-03.

| ID | Requisito | Backend | Frontend | Cómo se comprobó | Qué falta en el backend |
|---|---|---|---|---|---|
| RF-01 | Registrar entrada de productos | ✅ | ⬜ | `test_entradas.py`, `test_sesiones_reales.py`: flujo normal, excepciones, reversión ante fallos y entradas simultáneas | — |
| RF-02 | Registrar salida (uso o baja) | ✅ | ⬜ | `test_salidas.py`, `test_sesiones_reales.py`: uso, baja, lote vencido, stock insuficiente y salidas simultáneas. `test_contrato_1_1.py`: comentario de la baja | — |
| RF-03 | Generar alertas de stock y vencimiento | ✅ | ⬜ | `test_alertas.py`, `test_correcciones.py`: creación, cierre, filtro por rol, marcar como revisada y lote que vence hoy. `test_contrato_1_1.py`: filtro por tipo de producto. `test_sesiones_reales.py`: revisión diaria tras una caída | — |
| RF-04 | Autenticar funcionarios | ✅ | ⬜ | `test_auth.py`, `test_sesiones_reales.py`: contraseña, tarjeta simulada, bloqueo tras 5 intentos, expiración a los 15 minutos y consultas automáticas que no renuevan la sesión | — |
| RF-05 | Restringir funciones según el rol | ✅ | ⬜ | Pruebas de rechazo por rol y por tipo de producto en cada módulo; `test_sesiones_reales.py` comprueba que los rechazos queden registrados | — |
| RF-06 | Registrar y editar productos | ✅ | ⬜ | `test_productos.py`, `test_correcciones.py`, `test_contrato_1_1.py`: crear, editar, desactivar, reactivar y código duplicado | — |
| RF-07 | Gestionar cuentas de usuario | ✅ | ⬜ | `test_usuarios.py`, `test_correcciones.py`: crear, editar, desactivar, duplicados y única jefatura | — |
| RF-08 | Consultar el inventario | ✅ | ⬜ | `test_inventario.py`, `test_contrato_1_1.py`: búsqueda por nombre, código y lote, filtro por vencimiento, todos los estados y orden | — |
| RF-09 | Consultar el historial | ✅ | ⬜ | `test_historial.py`, `test_contrato_1_1.py`: filtros, código de lote, período, orden y stock después de cada movimiento | — |
| RF-10 | Generar reportes | ✅ | ⬜ | `test_reportes.py`, `test_correcciones.py`: cálculo del consumo, PDF, Excel y filtros del encabezado | — |
| RF-11 | Configurar parámetros de alerta | ✅ | ⬜ | `test_configuracion.py`, `test_correcciones.py`: rangos, productos pendientes y cambio de hora sin reiniciar | — |
| RF-12 | Registrar ajuste de movimiento | ✅ | ⬜ | `test_ajustes.py`, `test_contrato_1_1.py`: entrada, uso, ajuste repetido, motivo, stock negativo e historial del producto | — |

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

Última ejecución: **236 pruebas aprobadas, 0 fallidas** (02/01/2027, Python 3.13, Windows 11).

```bash
docker compose up -d db
cd backend
pip install -r requirements.txt
cp .env.example .env
pytest
```

Las instrucciones completas están en `backend/ESTRUCTURA.md`.
