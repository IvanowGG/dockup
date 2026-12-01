from __future__ import annotations

import io
import socket

import pytest
import yaml
from rich.console import Console

from dockup import cli
from dockup.system import next_free, port_free, write_files
from dockup.wizard import ScriptedAsker, parse_selection, run_wizard


def console() -> tuple[Console, io.StringIO]:
    buf = io.StringIO()
    return Console(file=buf, width=120, force_terminal=False, color_system=None), buf


@pytest.fixture
def busy_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("0.0.0.0", 0))  # noqa: S104
    s.listen(1)
    yield s.getsockname()[1]
    s.close()


def test_port_checks(busy_port):
    assert not port_free(busy_port)
    free = next_free(busy_port)
    assert free is not None and free != busy_port and port_free(free)
    assert next_free(busy_port, taken={busy_port + 1}) != busy_port + 1


def test_write_files_refuses_to_overwrite(tmp_path):
    write_files(tmp_path, {"a.txt": "1"})
    with pytest.raises(FileExistsError):
        write_files(tmp_path, {"a.txt": "2"})
    write_files(tmp_path, {"a.txt": "2"}, force=True)
    assert (tmp_path / "a.txt").read_text() == "2"


def test_parse_selection():
    assert parse_selection("1, 6 redis 6") == ["paper", "postgres", "redis"]
    with pytest.raises(ValueError):
        parse_selection("42")
    with pytest.raises(ValueError):
        parse_selection("  ")


def test_config_dry_run(tmp_path):
    answers = tmp_path / "answers.yml"
    answers.write_text(yaml.safe_dump({"project": "demo", "services": {"redis": {"port": 6390}}}))
    con, buf = console()
    code = cli.main(["--config", str(answers), "--dry-run", "--skip-port-check"], console=con)
    out = buf.getvalue()
    assert code == 0
    assert "docker-compose.yml" in out and "REDIS_PASSWORD=" in out and "127.0.0.1:${REDIS_PORT}:6379" in out
    assert not (tmp_path / "demo").exists()


def test_config_writes_files_without_starting(tmp_path):
    answers = tmp_path / "answers.yml"
    answers.write_text("project: demo\nservices:\n  uptime-kuma: {port: 3901}\n")
    con, buf = console()
    out_dir = tmp_path / "stack"
    assert cli.main(["--config", str(answers), "--output", str(out_dir), "--no-start", "--skip-port-check"], console=con) == 0
    compose = yaml.safe_load((out_dir / "docker-compose.yml").read_text())
    assert compose["services"]["uptime-kuma"]["ports"] == ["${UPTIME_KUMA_PORT}:3001"]
    assert "UPTIME_KUMA_PORT=3901" in (out_dir / ".env").read_text()
    assert "docker compose up -d" in " ".join(buf.getvalue().split())
    # Second run refuses to overwrite.
    assert cli.main(["--config", str(answers), "--output", str(out_dir), "--no-start", "--skip-port-check"], console=con) == 4


def test_config_detects_busy_ports(tmp_path, busy_port):
    answers = tmp_path / "answers.yml"
    answers.write_text(f"project: demo\nservices:\n  redis: {{port: {busy_port}}}\n")
    con, buf = console()
    assert cli.main(["--config", str(answers), "--dry-run"], console=con) == 3
    assert f"{busy_port}/tcp (redis.redis)" in buf.getvalue()


def test_config_errors(tmp_path):
    con, buf = console()
    assert cli.main(["--config", str(tmp_path / "missing.yml")], console=con) == 2
    bad = tmp_path / "bad.yml"
    bad.write_text("project: [unclosed")
    assert cli.main(["--config", str(bad)], console=con) == 2
    assert "not valid YAML" in " ".join(buf.getvalue().split())  # long temp paths wrap the line


def test_list_command():
    con, buf = console()
    assert cli.main(["list"], console=con) == 0
    for name in ("Minecraft Paper", "Velocity", "Uptime Kuma", "Nginx Proxy Manager", "PostgreSQL", "Redis"):
        assert name in buf.getvalue()


def test_interactive_wizard_with_retries(busy_port):
    con, buf = console()
    answers = ScriptedAsker(
        [
            "Bad Name",  # project: rejected
            "game",
            "1 2",  # paper + velocity
            str(busy_port),  # paper game port: busy, asked again
            "25570",
            "",  # rcon port default
            "",  # version
            "lots",  # memory: rejected
            "3G",
            "",  # motd
            "n",  # online mode
            "short",  # rcon password: rejected
            "",  # generate
            "25570",  # velocity port: already used in this stack
            "25580",
            "",  # velocity memory
            "",  # domain
            "Europe/Sofia",
        ]
    )
    result = run_wizard(answers, con, check_ports=True)
    out = buf.getvalue()
    assert result["project"] == "game"
    assert result["services"]["paper"]["ports"]["game"] == 25570
    assert result["services"]["paper"]["memory"] == "3G"
    assert result["services"]["paper"]["online_mode"] == "false"
    assert result["services"]["velocity"]["ports"]["proxy"] == 25580
    assert result["timezone"] == "Europe/Sofia"
    for msg in (
        "use lowercase letters",
        f"port {busy_port} is in use",
        "memory must look like",
        "at least 8",
        "already used by another service",
    ):
        assert msg in out
    assert not answers.answers


def test_interactive_main_dry_run():
    con, buf = console()
    asker = ScriptedAsker(["demo", "redis", "", "", "", "UTC"])
    assert cli.main(["--dry-run", "--skip-port-check"], console=con, asker=asker) == 0
    assert "REDIS_PASSWORD" in buf.getvalue()
