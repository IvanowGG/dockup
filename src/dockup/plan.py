"""The answers model: what the user wants, validated and with defaults filled in."""

from __future__ import annotations

import re
import secrets
import string
from dataclasses import dataclass, field
from typing import Any

from .catalog import CATALOG, Service

PROJECT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
MEMORY_RE = re.compile(r"^\d+[MG]$")
DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$")
_ALPHABET = string.ascii_letters + string.digits


class PlanError(ValueError):
    """Raised for invalid answers; the message is shown to the user."""


def generate_password(length: int = 24) -> str:
    """URL- and shell-safe random password."""
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def env_prefix(key: str) -> str:
    return key.upper().replace("-", "_")


@dataclass
class ServicePlan:
    service: Service
    ports: dict[str, int] = field(default_factory=dict)
    values: dict[str, str] = field(default_factory=dict)
    generated: set[str] = field(default_factory=set)

    @property
    def key(self) -> str:
        return self.service.key


@dataclass
class Plan:
    project: str
    services: list[ServicePlan]
    domain: str = ""
    timezone: str = "UTC"

    def host_ports(self) -> list[tuple[int, str, str]]:
        """(port, protocol, label) for every published port."""
        return [(port, p.protocol, f"{sp.key}.{p.name}") for sp in self.services for p in sp.service.ports for port in [sp.ports[p.name]]]


def normalize_memory(value: str) -> str:
    v = value.strip().upper().replace("B", "")
    if not MEMORY_RE.match(v):
        raise PlanError(f"memory must look like 512M or 2G, got {value!r}")
    amount, unit = int(v[:-1]), v[-1]
    mb = amount * 1024 if unit == "G" else amount
    if mb < 256 or mb > 64 * 1024:
        raise PlanError("memory must be between 256M and 64G")
    return v


def build_service(key: str, answers: dict[str, Any] | None) -> ServicePlan:
    if key not in CATALOG:
        raise PlanError(f"unknown service {key!r}; available: {', '.join(CATALOG)}")
    svc = CATALOG[key]
    answers = dict(answers or {})
    sp = ServicePlan(svc)
    # Ports: a single-port service may use `port:`, otherwise `ports: {name: number}`.
    port_answers = dict(answers.pop("ports", None) or {})
    if "port" in answers:
        port_answers.setdefault(svc.ports[0].name, answers.pop("port"))
    for p in svc.ports:
        raw = port_answers.pop(p.name, p.host)
        try:
            port = int(raw)
        except (TypeError, ValueError):
            raise PlanError(f"{key}: port {p.name} must be a number, got {raw!r}") from None
        if not 1 <= port <= 65535:
            raise PlanError(f"{key}: port {p.name} must be between 1 and 65535")
        sp.ports[p.name] = port
    if port_answers:
        raise PlanError(f"{key}: unknown port(s) {', '.join(port_answers)}; expected {', '.join(p.name for p in svc.ports)}")
    for q in svc.questions:
        raw = answers.pop(q.key, None)
        value = "" if raw is None else str(raw).strip()
        if isinstance(raw, bool):
            value = "true" if raw else "false"
        if q.kind == "password":
            if not value:
                value = generate_password()
                sp.generated.add(q.key)
            elif len(value) < 8:
                raise PlanError(f"{key}: {q.key} must be at least 8 characters (or leave it empty to generate one)")
            elif any(c in value for c in " '\"$`\\") or not value.isprintable():
                raise PlanError(f"{key}: {q.key} may not contain spaces, quotes, backslashes, $ or backticks")
        elif q.kind == "memory":
            value = normalize_memory(value or q.default)
        elif q.kind == "bool":
            value = (value or q.default).lower()
            if value not in {"true", "false"}:
                raise PlanError(f"{key}: {q.key} must be true or false")
        else:
            value = value or q.default
        sp.values[q.key] = value
    if answers:
        raise PlanError(f"{key}: unknown setting(s) {', '.join(sorted(answers))}")
    return sp


def build_plan(data: dict[str, Any]) -> Plan:
    """Validates a parsed answers file (or wizard answers) and fills in defaults."""
    if not isinstance(data, dict):
        raise PlanError("the answers file must be a mapping")
    data = dict(data)
    project = str(data.pop("project", "") or "").strip().lower()
    if not PROJECT_RE.match(project):
        raise PlanError("project must be 1-40 characters: lowercase letters, digits, - or _, starting with a letter or digit")
    domain = str(data.pop("domain", "") or "").strip().lower()
    if domain and not DOMAIN_RE.match(domain):
        raise PlanError(f"domain {domain!r} is not a valid host name")
    timezone = str(data.pop("timezone", "UTC") or "UTC").strip()
    raw_services = data.pop("services", None)
    if data:
        raise PlanError(f"unknown top-level key(s): {', '.join(sorted(data))}")
    if isinstance(raw_services, list):
        raw_services = {k: {} for k in raw_services}
    if not isinstance(raw_services, dict) or not raw_services:
        raise PlanError("choose at least one service under `services:`")
    services = [build_service(str(k), v) for k, v in raw_services.items()]
    plan = Plan(project=project, services=services, domain=domain, timezone=timezone)
    seen: dict[tuple[int, str], str] = {}
    for port, proto, label in plan.host_ports():
        if (port, proto) in seen:
            raise PlanError(f"host port {port}/{proto} is used twice: {seen[(port, proto)]} and {label}")
        seen[(port, proto)] = label
    return plan
