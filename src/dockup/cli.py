"""dockup command line."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax

from . import __version__
from .generate import render
from .plan import PlanError, build_plan
from .system import compose_up, port_free, write_files
from .wizard import RichAsker, run_wizard, services_table


def make_console() -> Console:
    # When piped on Windows, Rich would use the legacy console API and drop colours.
    return Console(legacy_windows=False if not sys.stdout.isatty() else None, highlight=False)


def load_answers(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PlanError(f"answers file not found: {path}") from None
    except yaml.YAMLError as exc:
        raise PlanError(f"{path} is not valid YAML: {exc}") from None
    return data or {}


EPILOG = """examples:
  dockup                          interactive wizard
  dockup --config answers.yml     no questions (for scripts and CI)
  dockup --config answers.yml --dry-run
  dockup list                     show the available services"""


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="dockup",
        description="Answer a few questions, get a docker-compose.yml + .env, and start it.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("command", nargs="?", choices=["init", "list"], default="init", help="init (default) or list the services")
    p.add_argument("-c", "--config", type=Path, help="answers YAML file (non-interactive)")
    p.add_argument("-o", "--output", type=Path, help="directory for the generated files (default: ./<project>)")
    p.add_argument("--dry-run", action="store_true", help="print the files instead of writing them")
    p.add_argument("--no-start", action="store_true", help="write the files but do not run docker compose up -d")
    p.add_argument("--force", action="store_true", help="overwrite existing files")
    p.add_argument("--skip-port-check", action="store_true", help="do not check that host ports are free")
    p.add_argument("--save-answers", type=Path, help="also save the wizard answers to this YAML file")
    p.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")
    p.add_argument("--version", action="version", version=f"dockup {__version__}")
    return p


def main(argv: list[str] | None = None, console: Console | None = None, asker=None) -> int:
    args = parser().parse_args(argv)
    console = console or make_console()
    if args.command == "list":
        console.print(services_table())
        return 0
    try:
        if args.config:
            answers = load_answers(args.config)
        else:
            console.print(Panel.fit("[bold]dockup[/] · answer a few questions, get a ready Docker stack", border_style="cyan"))
            answers = run_wizard(asker or RichAsker(console), console, check_ports=not args.skip_port_check)
            if args.save_answers:
                args.save_answers.write_text(yaml.safe_dump(answers, sort_keys=False), encoding="utf-8")
        plan = build_plan(answers)
    except PlanError as exc:
        console.print(f"[bold red]Error:[/] {exc}")
        return 2
    except (KeyboardInterrupt, EOFError):
        console.print("\n[yellow]Cancelled.[/]")
        return 130

    if args.config and not args.skip_port_check:
        busy = [f"{port}/{proto} ({label})" for port, proto, label in plan.host_ports() if not port_free(port, proto)]
        if busy:
            console.print(f"[bold red]Error:[/] these host ports are already in use: {', '.join(busy)}")
            console.print("Change them in the answers file or pass --skip-port-check.")
            return 3

    out = render(plan)
    files = {"docker-compose.yml": out.compose, ".env": out.env}
    if args.dry_run:
        console.print(
            Panel(
                Syntax(out.compose, "yaml", theme="ansi_dark", background_color="default", word_wrap=True),
                title="docker-compose.yml",
                border_style="cyan",
            )
        )
        console.print(
            Panel(
                Syntax(out.env, "bash", theme="ansi_dark", background_color="default", word_wrap=True), title=".env", border_style="yellow"
            )
        )
        _print_notes(console, out.notes)
        return 0

    directory = args.output or Path(plan.project)
    if (
        not args.yes
        and not args.config
        and asker is None
        and not RichAsker(console).confirm(f"Write the files to [bold]{directory}[/]?", True)
    ):
        return 1
    try:
        written = write_files(directory, files, force=args.force)
    except FileExistsError as exc:
        console.print(f"[bold red]Error:[/] already exists: {exc}. Use --force to overwrite.")
        return 4
    for path in written:
        console.print(f"[green]✓[/] wrote {path}")
    _print_notes(console, out.notes)
    if args.no_start:
        console.print(f"\nStart it with: [bold]cd {directory} && docker compose up -d[/]")
        return 0
    try:
        code = compose_up(directory)
    except RuntimeError as exc:
        console.print(f"[yellow]{exc}[/]")
        return 5
    if code == 0:
        console.print("[bold green]Your stack is running.[/] Check it with [bold]docker compose ps[/].")
    return code


def _print_notes(console: Console, notes: list[str]) -> None:
    if notes:
        console.print(Panel("\n".join(f"• {n}" for n in notes), title="Next steps", border_style="green"))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
