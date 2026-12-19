"""Start and verify SportSync's workspace-local Windows MySQL 8.4 instance."""

import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime" / "mysql"
DATA = RUNTIME / "data"
BOOTSTRAP = RUNTIME / "bootstrap.sql"
PROFILES = RUNTIME / "connection.json"
SECRET_KEY = RUNTIME / "django-secret"
MYSQLD = Path(os.environ.get(
    "SPORTSYNC_MYSQLD", r"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqld.exe",
))
HOST = "127.0.0.1"
PORT = 33084
DEV = "sportsync4_dev"
TEST = "sportsync4_test"


def port_open():
    try:
        with socket.create_connection((HOST, PORT), timeout=.3):
            return True
    except OSError:
        return False


def prepare_profiles():
    dml = "SELECT, INSERT, UPDATE, DELETE"
    ddl = "CREATE, ALTER, DROP, INDEX, REFERENCES"
    profiles = {}
    statements = [
        f"CREATE DATABASE {name} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
        for name in (DEV, TEST)
    ]
    statements.append(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{secrets.token_urlsafe(42)}';")
    for profile, database, user, permissions in (
        ("runtime", DEV, "sportsync4_runtime", dml),
        ("migrate", DEV, "sportsync4_migrate", f"{dml}, {ddl}"),
        ("test", TEST, "sportsync4_test", f"{dml}, {ddl}"),
    ):
        password = secrets.token_urlsafe(42)
        profiles[profile] = {"name": database, "user": user, "password": password, "host": HOST, "port": PORT}
        account = f"'{user}'@'{HOST}'"
        statements.append(f"CREATE USER {account} IDENTIFIED BY '{password}';")
        statements.append(f"GRANT {permissions} ON {database}.* TO {account};")
    PROFILES.write_text(json.dumps(profiles), encoding="utf-8")
    SECRET_KEY.write_text(secrets.token_urlsafe(64), encoding="utf-8")
    BOOTSTRAP.write_text("\n".join(statements) + "\n", encoding="utf-8")


def verify(quiet=False):
    import MySQLdb

    profiles = json.loads(PROFILES.read_text(encoding="utf-8"))
    for name, profile in profiles.items():
        if (profile["host"], profile["port"]) != (HOST, PORT):
            raise RuntimeError("Profile points outside the approved local instance.")
        connection = MySQLdb.connect(
            host=HOST, port=PORT, db=profile["name"], user=profile["user"],
            password=profile["password"], connect_timeout=3,
        )
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT DATABASE(), @@port, VERSION(), @@version_comment")
                schema, port, version, vendor = cursor.fetchone()
            parts = version.split(".")
            if schema != profile["name"] or port != PORT or "MySQL" not in vendor or parts[:2] != ["8", "4"]:
                raise RuntimeError("The connection is not the expected MySQL 8.4 instance.")
            if not quiet:
                print(f"MySQL {version} connected on {HOST}:{port} ({name}: {schema}).", flush=True)
        finally:
            connection.close()


def start():
    if port_open():
        verify()
        return
    version = subprocess.check_output([str(MYSQLD), "--no-defaults", "--version"], text=True)
    if "Ver 8.4." not in version:
        raise RuntimeError("The selected server binary is not MySQL 8.4.")
    RUNTIME.mkdir(parents=True, exist_ok=True)
    base = [str(MYSQLD), "--no-defaults", f"--datadir={DATA}", f"--log-error={RUNTIME / 'server.log'}"]
    if not (DATA / "mysql.ibd").is_file():
        DATA.mkdir(exist_ok=True)
        if any(DATA.iterdir()):
            raise RuntimeError("The workspace MySQL datadir is incomplete. Inspect its private server log.")
        subprocess.run([*base, "--initialize-insecure"], check=True)
        prepare_profiles()
    if not PROFILES.is_file():
        raise RuntimeError("Local MySQL profiles are missing. Inspect the workspace data directory.")
    command = [*base, f"--port={PORT}", f"--bind-address={HOST}", "--mysqlx=OFF", "--skip-name-resolve"]
    if BOOTSTRAP.is_file():
        command.append(f"--init-file={BOOTSTRAP}")
    process = subprocess.Popen(command, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for _ in range(60):
            if process.poll() is not None:
                raise RuntimeError("MySQL exited. Inspect the private workspace server log.")
            if port_open():
                verify()
                BOOTSTRAP.unlink(missing_ok=True)
                break
            time.sleep(.5)
        else:
            raise RuntimeError("MySQL did not open the approved loopback port within 30 seconds.")
        return process.wait()
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait()


def manage(profile, arguments):
    if not arguments:
        raise RuntimeError("Supply a Django management command.")
    if arguments[0] == "test":
        if profile != "test":
            raise RuntimeError("Use the test profile to run the test suite.")
        arguments = [*arguments, "--keepdb", "--noinput"]
    elif profile == "test" and arguments[0] != "check":
        raise RuntimeError("The test profile is reserved for checks and tests.")
    environment = os.environ | {
        "SPORTSYNC_DEBUG": "1",
        "SPORTSYNC_LOCAL_DB_PROFILE": profile,
        "SPORTSYNC_SECRET_KEY": SECRET_KEY.read_text(encoding="utf-8"),
    }
    backend = ROOT / "backend"
    return subprocess.call([sys.executable, str(backend / "manage.py"), *arguments], cwd=backend, env=environment)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("start")
    commands.add_parser("verify")
    django = commands.add_parser("manage")
    django.add_argument("profile", choices=["runtime", "migrate", "test"])
    django.add_argument("arguments", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    if options.action == "start":
        return start()
    if options.action == "verify":
        return verify()
    return manage(options.profile, options.arguments)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except Exception as error:
        if isinstance(error, (RuntimeError, FileNotFoundError)):
            print(f"Local setup failed: {error}", file=sys.stderr)
        else:
            print(f"Local setup failed ({type(error).__name__}). Check the private workspace server log.", file=sys.stderr)
        raise SystemExit(1) from None
