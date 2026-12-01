"""Interactive questions. The Asker protocol lets tests script the answers."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, Protocol

from rich.console import Console
from rich.prompt import Confirm, IntPrompt, Prompt
from rich.table import Table

from .catalog import CATALOG, Question
from .plan import PROJECT_RE, PlanError, build_service, env_prefix, normalize_memory
from .system import next_free, port_free


class Asker(Protocol):
    def text(self, prompt: str, default: str = "", password: bool = False) -> str: ...
    def integer(self, prompt: str, default: int) -> int: ...
    def confirm(self, prompt: str, default: bool = True) -> bool: ...


class RichAsker:
    def __init__(self, console: Console) -> None:
        self.console = console

    def text(self, prompt: str, default: str = "", password: bool = False) -> str:
        return Prompt.ask(prompt, default=default, password=password, console=self.console, show_default=bool(default))

    def integer(self, prompt: str, default: int) -> int:
        return IntPrompt.ask(prompt, default=default, console=self.console)

    def confirm(self, prompt: str, default: bool = True) -> bool:
        return Confirm.ask(prompt, default=default, console=self.console)


class ScriptedAsker:
    """Answers from a list (an empty string means "accept the default")."""

    def __init__(self, answers: Iterable[str], console: Console | None = None) -> None:
        self.answers = list(answers)
        self.console = console

    def _next(self, prompt: str, default: str) -> str:
        if not self.answers:
            raise AssertionError(f"no scripted answer for: {prompt}")
        value = self.answers.pop(0)
        if self.console:
            shown = value if value else default
            self.console.print(
                f"[bold]{prompt}[/] [dim]({default})[/]: [cyan]{shown}[/]" if default else f"[bold]{prompt}[/]: [cyan]{shown}[/]"
            )
        return value or default

    def text(self, prompt: str, default: str = "", password: bool = False) -> str:
        value = self._next(prompt, default)
        return value

    def integer(self, prompt: str, default: int) -> int:
        return int(self._next(prompt, str(default)))

    def confirm(self, prompt: str, default: bool = True) -> bool:
        return self._next(prompt, "y" if default else "n").lower().startswith("y")


def services_table() -> Table:
    table = Table(title="Available services", header_style="bold magenta", title_style="bold", expand=False)
    table.add_column("#", justify="right", style="dim")
    table.add_column("Key", style="bold cyan")
    table.add_column("Service")
    table.add_column("Ports", style="green")
    table.add_column("Category", style="dim")
    for i, s in enumerate(CATALOG.values(), 1):
        table.add_row(str(i), s.key, f"{s.name}\n[dim]{s.description}[/]", ", ".join(str(p.host) for p in s.ports), s.category)
    return table


def parse_selection(text: str) -> list[str]:
    """Accepts keys or numbers separated by commas or spaces: "1, 6 redis"."""
    keys = list(CATALOG)
    chosen: list[str] = []
    for token in text.replace(",", " ").split():
        token = token.strip().lower()
        if token.isdigit() and 1 <= int(token) <= len(keys):
            key = keys[int(token) - 1]
        elif token in CATALOG:
            key = token
        else:
            raise PlanError(f"unknown service {token!r}")
        if key not in chosen:
            chosen.append(key)
    if not chosen:
        raise PlanError("choose at least one service")
    return chosen


def _retry(console: Console, fn: Callable[[], Any]) -> Any:
    while True:
        try:
            return fn()
        except PlanError as exc:
            console.print(f"[red]✗ {exc}[/]")


def ask_question(asker: Asker, console: Console, q: Question) -> str:
    def once() -> str:
        if q.kind == "password":
            value = asker.text(f"  {q.prompt} [dim](empty = generate)[/]", "", password=True)
            if value and len(value) < 8:
                raise PlanError("use at least 8 characters, or leave it empty")
            return value
        if q.kind == "bool":
            return "true" if asker.confirm(f"  {q.prompt}", q.default == "true") else "false"
        if q.kind == "memory":
            return normalize_memory(asker.text(f"  {q.prompt}", q.default))
        return asker.text(f"  {q.prompt}", q.default)

    return _retry(console, once)


def run_wizard(asker: Asker, console: Console, check_ports: bool = True) -> dict[str, Any]:
    """Asks everything and returns an answers dict (the same shape as answers.yml)."""
    console.print(services_table())

    def project() -> str:
        value = asker.text("Project name (used for container names)", "mystack").strip().lower()
        if not PROJECT_RE.match(value):
            raise PlanError("use lowercase letters, digits, - or _")
        return value

    answers: dict[str, Any] = {"project": _retry(console, project)}
    keys = _retry(console, lambda: parse_selection(asker.text("Services to set up (numbers or keys, e.g. 1 6 8)", "")))
    used: set[int] = set()
    services: dict[str, Any] = {}
    for key in keys:
        svc = CATALOG[key]
        console.rule(f"[bold]{svc.name}[/]")
        entry: dict[str, Any] = {"ports": {}}
        for p in svc.ports:
            default = p.host
            if check_ports and (default in used or not port_free(default, p.protocol)):
                suggestion = next_free(default + 1, p.protocol, used) or default
                console.print(f"  [yellow]Port {default} is busy; suggesting {suggestion}.[/]")
                default = suggestion

            def port(p=p, default=default) -> int:
                value = asker.integer(f"  Host port for {p.name} (container {p.container})", default)
                if not 1 <= value <= 65535:
                    raise PlanError("ports go from 1 to 65535")
                if value in used:
                    raise PlanError(f"port {value} is already used by another service in this stack")
                if check_ports and not port_free(value, p.protocol):
                    raise PlanError(f"port {value} is in use on this machine")
                return value

            value = _retry(console, port)
            used.add(value)
            entry["ports"][p.name] = value
        for q in svc.questions:
            entry[q.key] = ask_question(asker, console, q)
        build_service(key, dict(entry))  # validate now, while we can still ask again
        services[key] = entry
    answers["services"] = services
    console.rule("[bold]General[/]")

    def domain() -> str:
        value = asker.text("Domain for web services (optional, e.g. example.com)", "").strip().lower()
        if value:
            from .plan import DOMAIN_RE

            if not DOMAIN_RE.match(value):
                raise PlanError("that is not a valid host name")
        return value

    answers["domain"] = _retry(console, domain)
    answers["timezone"] = asker.text("Time zone", "UTC")
    return answers


def env_names(key: str) -> str:
    return env_prefix(key)
