from __future__ import annotations

import re
from datetime import datetime, timezone

import pytest
import yaml

from dockup.catalog import CATALOG
from dockup.generate import _quote, render
from dockup.plan import PlanError, build_plan, generate_password, normalize_memory

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


def env_dict(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            k, v = line.split("=", 1)
            out[k] = v.split("  #")[0].strip("'")
    return out


def test_every_service_renders_valid_compose():
    plan = build_plan({"project": "all", "services": {k: {} for k in CATALOG if k not in {"paper", "npm"}}})
    out = render(plan, NOW)
    data = yaml.safe_load(out.compose)
    assert data["name"] == "all"
    assert set(data["services"]) == set(CATALOG) - {"paper", "npm"}
    env = env_dict(out.env)
    for name, svc in data["services"].items():
        assert svc["container_name"] == f"all-{name}"
        assert svc["restart"] == "unless-stopped"
        assert svc["environment"]["TZ"] == "${TZ}"
        # every ${VAR} referenced in the compose file is defined in .env
        for var in re.findall(r"\$\{(\w+)\}", yaml.safe_dump(svc)):
            assert var in env, f"{name}: {var} missing from .env"


def test_minecraft_paper_and_velocity():
    plan = build_plan(
        {
            "project": "smp",
            "services": {
                "paper": {"memory": "4g", "version": "1.21.4", "online_mode": False, "ports": {"game": 25566}},
                "velocity": {},
            },
        }
    )
    out = render(plan, NOW)
    data = yaml.safe_load(out.compose)
    paper = data["services"]["paper"]
    assert paper["environment"]["EULA"] == "TRUE" and paper["environment"]["TYPE"] == "PAPER"
    assert paper["ports"] == ["${PAPER_GAME_PORT}:25565", "127.0.0.1:${PAPER_RCON_PORT}:25575"]
    assert paper["tty"] is True
    env = env_dict(out.env)
    assert env["PAPER_MEMORY"] == "4G" and env["PAPER_ONLINE_MODE"] == "false" and env["PAPER_GAME_PORT"] == "25566"
    assert len(env["PAPER_RCON_PASSWORD"]) == 24
    assert "PAPER_RCON_PASSWORD=" in out.env and "# generated" in out.env
    assert data["services"]["velocity"]["environment"]["TYPE"] == "VELOCITY"
    assert any("EULA" in n for n in out.notes)


def test_databases_bind_locally_and_have_healthchecks():
    plan = build_plan({"project": "db", "services": {"postgres": {"password": "correct-horse"}, "redis": {}, "mariadb": {}}})
    data = yaml.safe_load(render(plan, NOW).compose)
    for name in ("postgres", "redis", "mariadb"):
        svc = data["services"][name]
        assert svc["ports"][0].startswith("127.0.0.1:")
        assert "healthcheck" in svc
    assert data["services"]["postgres"]["environment"]["POSTGRES_PASSWORD"] == "${POSTGRES_PASSWORD}"
    assert "$$REDIS_PASSWORD" in data["services"]["redis"]["command"][2]


def test_node_app_and_domain_notes_with_npm():
    plan = build_plan({"project": "shop", "domain": "Example.COM", "services": {"node": {"start": "node server.js"}, "npm": {}}})
    out = render(plan, NOW)
    node = yaml.safe_load(out.compose)["services"]["node"]
    assert node["command"] == ["sh", "-c", "npm ci && node server.js"]
    assert node["volumes"] == ["./app:/app"]
    assert "DOMAIN=example.com" in out.env
    assert "Proxy host: node.example.com -> http://shop-node:3000 (add it in Nginx Proxy Manager)" in out.notes


def test_domain_without_proxy_gives_a_hint():
    out = render(build_plan({"project": "x", "domain": "x.dev", "services": ["uptime-kuma"]}), NOW)
    assert any("reverse proxy" in n for n in out.notes)


@pytest.mark.parametrize(
    ("answers", "message"),
    [
        ({"project": "Bad Name!", "services": ["redis"]}, "project must be"),
        ({"project": "ok", "services": {}}, "at least one service"),
        ({"project": "ok", "services": ["mongodb"]}, "unknown service 'mongodb'"),
        ({"project": "ok", "services": {"redis": {"port": 70000}}}, "between 1 and 65535"),
        ({"project": "ok", "services": {"redis": {"port": "abc"}}}, "must be a number"),
        ({"project": "ok", "services": {"npm": {"ports": {"web": 8080}}}}, "unknown port(s) web"),
        ({"project": "ok", "services": {"redis": {"colour": "red"}}}, "unknown setting(s) colour"),
        ({"project": "ok", "services": {"postgres": {"password": "short"}}}, "at least 8"),
        ({"project": "ok", "services": {"postgres": {"password": "has space in it"}}}, "may not contain"),
        ({"project": "ok", "services": {"paper": {"memory": "lots"}}}, "memory must look like"),
        ({"project": "ok", "services": {"paper": {"online_mode": "maybe"}}}, "true or false"),
        ({"project": "ok", "domain": "not a domain", "services": ["redis"]}, "not a valid host name"),
        ({"project": "ok", "services": {"uptime-kuma": {"port": 9443}, "portainer": {}}}, "host port 9443/tcp is used twice"),
        ({"project": "ok", "services": ["redis"], "extra": 1}, "unknown top-level key"),
        ("just a string", "must be a mapping"),
    ],
)
def test_invalid_answers(answers, message):
    with pytest.raises(PlanError, match=re.escape(message)):
        build_plan(answers)


def test_helpers():
    assert normalize_memory("2g") == "2G" and normalize_memory("512MB") == "512M"
    with pytest.raises(PlanError):
        normalize_memory("128M")
    pw = generate_password()
    assert len(pw) == 24 and pw.isalnum() and pw != generate_password()
    assert _quote("plain") == "plain"
    assert _quote("two words") == "'two words'"
    assert _quote("it's") == '"it\'s"'
    assert _quote("") == "''"
    with pytest.raises(ValueError):
        _quote("it's $5")
