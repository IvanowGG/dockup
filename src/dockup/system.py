"""Interaction with the host: free ports, files and docker compose."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
from pathlib import Path


def port_free(port: int, protocol: str = "tcp", host: str = "0.0.0.0") -> bool:  # noqa: S104 - we test the public bind
    """True if nothing is listening on the port (we can bind it ourselves)."""
    kind = socket.SOCK_DGRAM if protocol == "udp" else socket.SOCK_STREAM
    with socket.socket(socket.AF_INET, kind) as s:
        if os.name != "nt":  # on Windows SO_REUSEADDR would let us bind a busy port
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError:
            return False
    return True


def next_free(port: int, protocol: str = "tcp", taken: set[int] | None = None, limit: int = 200) -> int | None:
    taken = taken or set()
    for candidate in range(port, min(port + limit, 65536)):
        if candidate not in taken and port_free(candidate, protocol):
            return candidate
    return None


def write_files(directory: Path, files: dict[str, str], force: bool = False) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    existing = [directory / n for n in files if (directory / n).exists()]
    if existing and not force:
        raise FileExistsError(", ".join(str(p) for p in existing))
    written = []
    for name, content in files.items():
        path = directory / name
        path.write_text(content, encoding="utf-8", newline="\n")
        if name == ".env" and os.name != "nt":
            path.chmod(0o600)
        written.append(path)
    return written


def docker_compose_cmd() -> list[str] | None:
    """The compose command available on this machine, or None."""
    if shutil.which("docker"):
        probe = subprocess.run(["docker", "compose", "version"], capture_output=True, text=True, check=False)  # noqa: S607
        if probe.returncode == 0:
            return ["docker", "compose"]
    if shutil.which("docker-compose"):
        return ["docker-compose"]
    return None


def compose_up(directory: Path) -> int:
    cmd = docker_compose_cmd()
    if cmd is None:
        raise RuntimeError("Docker Compose was not found. Install Docker, then run `docker compose up -d` in " + str(directory))
    return subprocess.run([*cmd, "up", "-d"], cwd=directory, check=False).returncode  # noqa: S603
