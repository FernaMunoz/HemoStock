"""
RNF-04 e IND-03: carga 5 años de movimientos simulados en una base de prueba.

Supone 200 productos y 31 lotes por producto, uno cada 61 días: unos 65 movimientos
al día. Requiere las migraciones y `python -m app.seed`. Uso, desde backend/:

    DATABASE_URL=postgresql://.../hemostock_test_carga python -m tests.carga.cargar_5_anios
"""

from sqlalchemy import text

from app.db import engine

_PRODUCTOS = """
INSERT INTO producto (codigo_barras, nombre, tipo, unidad_medida, stock_minimo, activo,
                      creado_por, creado_en)
SELECT 'CAR-' || lpad(n::text, 4, '0'), 'Producto de carga ' || lpad(n::text, 4, '0'),
       t.tipo::tipo_producto, 'caja', 20, true, u.id, now() - interval '5 years'
FROM generate_series(1, 200) n
CROSS JOIN LATERAL (SELECT CASE n % 2 WHEN 0 THEN 'insumo' ELSE 'reactivo' END AS tipo) t
JOIN usuario u ON u.nombre_usuario = CASE n % 2 WHEN 0 THEN 'tens1' ELSE 'tm1' END
"""

# k = 0 es el lote más nuevo, recibido hace 12 días
_LOTES = """
INSERT INTO lote (producto_id, codigo_lote, fecha_vencimiento, stock)
SELECT p.id, 'L' || p.id || '-' || lpad(k::text, 2, '0'), current_date - 12 - 61 * k + 450, 0
FROM producto p CROSS JOIN generate_series(0, 30) k
WHERE p.codigo_barras LIKE 'CAR-%'
"""

# Cada lote: una entrada de 40, usos de 2 cada 3 días y, si ya se agotó, una baja final.
# En uno de cada 10 lotes agotados se corrige el primer uso (2 → 1) y la baja es de 3.
_LOTES_CARGA = """
WITH l AS (
    SELECT l.id, p.creado_por AS usuario, k, (k >= 3 AND l.id % 10 = 0) AS ajustado,
           now() - make_interval(days => 12 + 61 * k) AS recibido
    FROM lote l JOIN producto p ON p.id = l.producto_id
    CROSS JOIN LATERAL (SELECT right(l.codigo_lote, 2)::int AS k) n
    WHERE p.codigo_barras LIKE 'CAR-%'
)
"""

_MOVIMIENTOS = (
    """
INSERT INTO movimiento (tipo, lote_id, cantidad, variacion_stock, usuario_id, fecha_hora,
                        documento_respaldo, motivo, id_cliente)
"""
    + _LOTES_CARGA
    + """
SELECT tipo::tipo_movimiento, id, cantidad, variacion, usuario, fecha, documento, motivo,
       gen_random_uuid()
FROM (
    SELECT 'entrada' AS tipo, id, 40 AS cantidad, 40 AS variacion, usuario,
           recibido AS fecha, 'FAC-' || id AS documento, NULL AS motivo
    FROM l
    UNION ALL
    SELECT 'uso', id, 2, -2, usuario, recibido + make_interval(days => 3 * n), NULL, NULL
    FROM l CROSS JOIN generate_series(1, 19) n
    WHERE n <= CASE k WHEN 0 THEN 3 WHEN 1 THEN 9 WHEN 2 THEN 15 ELSE 19 END
    UNION ALL
    SELECT 'baja', id, 2 + ajustado::int, -2 - ajustado::int, usuario,
           recibido + interval '60 days', NULL, 'danado'
    FROM l WHERE k >= 3
) m
ORDER BY fecha
"""
)

_AJUSTES = (
    """
INSERT INTO movimiento (tipo, lote_id, cantidad, variacion_stock, usuario_id, fecha_hora,
                        motivo, movimiento_original_id, id_cliente)
"""
    + _LOTES_CARGA
    + """
SELECT 'ajuste', l.id, 1, 1, l.usuario, m.fecha_hora + interval '1 hour',
       'Error al contar las unidades', m.id, gen_random_uuid()
FROM l JOIN LATERAL (
    SELECT id, fecha_hora FROM movimiento WHERE lote_id = l.id AND tipo = 'uso'
    ORDER BY fecha_hora LIMIT 1
) m ON true
WHERE l.ajustado
"""
)

_STOCK = """
UPDATE lote SET stock = s.total
FROM (SELECT lote_id, sum(variacion_stock) AS total FROM movimiento GROUP BY lote_id) s
WHERE s.lote_id = lote.id AND lote.codigo_lote ~ '^L[0-9]+-[0-9]{2}$'
"""

if __name__ == "__main__":
    if "test" not in (engine.url.database or ""):
        raise SystemExit("Solo se puede cargar en una base de prueba (con «test» en el nombre).")
    with engine.begin() as conexion:
        for sql in (_PRODUCTOS, _LOTES, _MOVIMIENTOS, _AJUSTES, _STOCK):
            conexion.execute(text(sql))
        total, desde, hasta = conexion.execute(
            text("SELECT count(*), min(fecha_hora)::date, max(fecha_hora)::date FROM movimiento")
        ).one()
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conexion:
        conexion.execute(text("VACUUM ANALYZE"))
    print(f"{total} movimientos, del {desde} al {hasta}")
