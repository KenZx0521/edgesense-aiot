#!/bin/bash
set -eu
psql -v ON_ERROR_STOP=1 -U postgres <<'SQL'
\getenv writer P3_WRITER
\getenv reader P3_READER
CREATE USER ingest PASSWORD :'writer';
CREATE USER dashboard PASSWORD :'reader';
GRANT CREATE ON SCHEMA public TO ingest;
ALTER DEFAULT PRIVILEGES FOR ROLE ingest IN SCHEMA public GRANT SELECT ON TABLES TO dashboard;
SQL
