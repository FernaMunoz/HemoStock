#!/bin/sh
# Respalda la base. Sin argumentos, lo hace cada 30 minutos y conserva 7 días (RNF-02).
# Con un archivo, hace un solo respaldo.
respaldar() {
    # Se renombra al terminar, así nunca queda un respaldo incompleto con nombre válido
    if pg_dump -Fc -f "$1.parcial" && mv "$1.parcial" "$1"; then
        echo "$(date '+%F %T') respaldo correcto: $1 ($(du -h "$1" | cut -f1))"
    else
        echo "$(date '+%F %T') ERROR: no se pudo respaldar la base" >&2
        rm -f "$1.parcial"
        return 1
    fi
}

if [ -n "$1" ]; then
    respaldar "$1"
    exit
fi

while true; do
    respaldar "/respaldos/hemostock_$(date +%Y-%m-%d_%H%M).dump" &&
        find /respaldos -name 'hemostock_*.dump' -mtime +7 -delete
    sleep 1800
done
