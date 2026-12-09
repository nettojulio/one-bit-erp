"""Leitura técnica periódica; DSN exclusivamente por variável de ambiente."""

import argparse
from datetime import datetime,timezone
import json
import os
import sys
import time

import psycopg
from psycopg.conninfo import conninfo_to_dict


class MaintenanceError(Exception):
    pass


def check_once(dsn,*,allow_local=False):
    if not dsn:
        raise MaintenanceError("configuration")
    try:
        config = conninfo_to_dict(dsn)
    except psycopg.Error:
        raise MaintenanceError("configuration") from None
    # hostaddr/múltiplos hosts não podem mudar o destino que foi validado.
    host = config.get("host","")
    local = host in {"127.0.0.1","localhost","::1"}
    if (not host or "," in host or config.get("hostaddr") or (local and not allow_local)
            or (not local and config.get("sslmode") not in {"require","verify-ca","verify-full"})):
        raise MaintenanceError("configuration")
    with psycopg.connect(dsn,connect_timeout=5,prepare_threshold=None,options="-c statement_timeout=5000 -c lock_timeout=2000") as connection:
        connection.execute("SET TRANSACTION READ ONLY")
        role = connection.execute("SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()
        if not role or any(role):
            raise MaintenanceError("privileges")
        member = connection.execute("SELECT pg_has_role(current_user,'sit_erp_monitor','MEMBER')").fetchone()
        if not member or not member[0]:
            raise MaintenanceError("privileges")
        if connection.execute("SELECT id FROM sit_maintenance.probe WHERE id=1").fetchone() != (1,):
            raise MaintenanceError("probe")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-local",action="store_true",help="Somente para verificação local explícita; não usar no workflow remoto.")
    args = parser.parse_args(argv)
    started = time.monotonic()
    dsn = os.getenv("SUPABASE_MAINTENANCE_DSN","")
    for attempt in range(1,4):
        try:
            check_once(dsn,allow_local=args.allow_local)
        except MaintenanceError as error:
            code = str(error)
        except psycopg.OperationalError:
            code = "connection"
        except psycopg.Error:
            code = "database"
        except (ValueError,OSError):
            code = "configuration"
        else:
            emit("ok",attempt,started)
            return 0
        # Nunca emitir mensagem/traceback do driver: pode conter credenciais/host.
        emit(code,attempt,started)
        if code != "connection" or attempt == 3:
            return 1
        time.sleep(attempt*2)
    return 1


def emit(status,attempt,started):
    print(json.dumps(dict(time_utc=datetime.now(timezone.utc).isoformat(),status=status,attempt=attempt,
                          duration_seconds=round(time.monotonic()-started,3))),flush=True)


if __name__ == "__main__":
    sys.exit(main())
