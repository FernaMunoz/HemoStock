#!/bin/bash
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE DATABASE hemostock_test;
    GRANT ALL PRIVILEGES ON DATABASE hemostock_test TO hemostock;
EOSQL
