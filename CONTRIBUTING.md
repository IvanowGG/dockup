# Contributing

Thanks for helping improve dockup!

1. Fork the repo and create a branch: `git checkout -b feat/my-service`.
2. `python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"`.
3. **Adding a service**: add it to `src/dockup/catalog.py`, handle its environment in `generate.py` if needed, add an example to `examples/` and a test in `tests/test_generate.py`. CI checks every example with `docker compose config`.
4. Before opening a PR, run:
   ```bash
   ruff check . && ruff format --check . && pytest -q
   ```
5. Use [Conventional Commits](https://www.conventionalcommits.org/) and add an entry under *Unreleased* in `CHANGELOG.md`.

Secrets must only ever go to `.env`, never into `docker-compose.yml`.
