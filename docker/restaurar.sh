#!/bin/sh
# Reemplaza la base por el respaldo indicado. Antes hay que detener la API.
set -e
[ -f "$1" ] || { echo "Uso: restaurar.sh /respaldos/archivo.dump" >&2; exit 1; }
pg_restore --list "$1" > /dev/null  # no se borra nada si el archivo no se puede leer
dropdb --if-exists --force "$PGDATABASE"
createdb "$PGDATABASE"
pg_restore --exit-on-error -d "$PGDATABASE" "$1"
echo "Base $PGDATABASE restaurada desde $1"
