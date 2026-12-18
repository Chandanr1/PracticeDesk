"""Windows x64 launcher for a loopback-only development stack."""
import argparse
import os
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

from dotenv import dotenv_values
from configure import ROOT, configure

APP = ROOT / "app"
sys.path.insert(0, str(APP))
from assets import download, model
from init_db import provision

DATA = ROOT / "data"
BIN = DATA / "package/native/bin"
CLUSTER = DATA / "pgdata"
STOP = DATA / "stop"
ARCHIVE = DATA / "postgres17.tgz"
URL = "https://registry.npmjs.org/@embedded-postgres/windows-x64/-/windows-x64-17.12.0-beta.19.tgz"
DIGEST = "7abb702ed3b9b82fe2807e48938f53638ee61f91f9f79454895c28b9205b956a"


def setup():
    configure()
    model(DATA / "tessdata")
    download(ARCHIVE, URL, DIGEST)
    if not (BIN / "pg_ctl.exe").exists():
        with tarfile.open(ARCHIVE) as archive:
            files = [f for f in archive if f.isfile() and f.name.startswith("package/native/")]
            archive.extractall(DATA, members=files, filter="data")
    subprocess.run([BIN / "postgres.exe", "--version"], check=True)


def pg(*args, **kwargs):
    return subprocess.run([BIN / "pg_ctl.exe", "-D", CLUSTER, *args], **kwargs)


def database():
    if not (CLUSTER / "PG_VERSION").exists():
        with tempfile.NamedTemporaryFile(mode="w", delete_on_close=False) as pw:
            pw.write(os.environ["PG_ADMIN_PASSWORD"] + "\n")
            pw.close()
            subprocess.run([
                BIN / "initdb.exe", "-D", CLUSTER, "-U", "postgres", f"--pwfile={pw.name}",
                "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C",
            ], stdout=subprocess.DEVNULL, check=True)
    if pg("status", capture_output=True).returncode != 0:
        pg("start", "-w", "-l", DATA / "postgres.log", "-o",
           "-p 55432 -h 127.0.0.1 -c log_statement=none -c log_min_error_statement=panic "
           "-c log_error_verbosity=terse",
           check=True)
    provision()


def serve():
    if STOP.exists():
        STOP.unlink()
    processes = []
    try:
        subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], cwd=APP, check=True)
        worker_env = {**os.environ, "WORKER_HEARTBEAT": str(DATA / "worker-heartbeat")}
        processes.append(subprocess.Popen(
            [sys.executable, "manage.py", "worker"], cwd=APP, env=worker_env))
        processes.append(subprocess.Popen(
            [sys.executable, "-m", "waitress", "--listen=127.0.0.1:8000", "config.wsgi:application"],
            cwd=APP))
        print("Practice Desk at http://127.0.0.1:8000/  (Ctrl+C to stop)", flush=True)
        while not STOP.exists():
            if any(p.poll() is not None for p in processes):
                raise RuntimeError("A service stopped unexpectedly.")
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=15)
        pg("stop", "-m", "fast", "-w", check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["setup", "start", "stop"])
    command = parser.parse_args().command
    if command == "stop":
        STOP.touch()
    elif command == "setup":
        setup()
    else:
        with socket.socket() as port_check:
            if port_check.connect_ex(("127.0.0.1", 8000)) == 0:
                sys.exit("Port 8000 is busy. Stop the existing stack before restarting.")
        os.environ.update({k:v for k,v in dotenv_values(ROOT / ".env").items() if v is not None})
        if os.getenv("PUBLIC_HOST"):
            sys.exit("This development launcher accepts loopback HTTP only.")
        os.environ.update(DB_HOST="127.0.0.1", DB_PORT="55432")
        database()
        del os.environ["PG_ADMIN_PASSWORD"]
        serve()
