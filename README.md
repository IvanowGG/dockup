<div align="center">

# 🐳 dockup

**Answer a few questions, get a working `docker-compose.yml` + `.env` for common self-hosted services, and start it. Or skip the questions with `--config answers.yml`.**

[![CI](https://github.com/IvanowGG/dockup/actions/workflows/ci.yml/badge.svg)](https://github.com/IvanowGG/dockup/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/IvanowGG/dockup?sort=semver)](https://github.com/IvanowGG/dockup/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?logo=python&logoColor=white)
![pipx](https://img.shields.io/badge/install-pipx-2a6db2)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ed?logo=docker&logoColor=white)

<img src="docs/screenshots/wizard.png" alt="An interactive dockup session that sets up a Minecraft Paper server behind a Velocity proxy" width="760" />

</div>

## Features

- **Nine services ready to go**: Minecraft **Paper**, **Velocity** proxy, a **Node.js** app from a local folder, **Uptime Kuma**, **Nginx Proxy Manager**, **PostgreSQL**, **MariaDB**, **Redis** and **Portainer**. Combine any of them in one stack.
- **Asks only what matters**: host ports, JVM memory, Minecraft version and MOTD, database users and names, passwords, a domain and the time zone. Every question has a sensible default.
- **Passwords generated for you**: leave a password empty and dockup creates a 24-character random one (marked `# generated` in `.env`).
- **Port checks**: busy ports are detected before anything is written; the wizard suggests the next free port, and the same port can't be used twice in one stack.
- **Safe defaults**: databases bind to `127.0.0.1` only, every service restarts `unless-stopped`, Postgres/MariaDB/Redis get health checks, secrets live in `.env` (mode `600` on Linux/macOS) and the compose file only references them (`${POSTGRES_PASSWORD}`).
- **Domain-aware**: with a domain and Nginx Proxy Manager, dockup prints the exact proxy hosts to add (`node.example.com → http://shop-node:3000`).
- **Starts the stack**: runs `docker compose up -d` (or `docker-compose`) at the end, unless you pass `--no-start`.
- **Non-interactive mode** for scripts and CI: `dockup --config answers.yml`, with `--dry-run` to print the files instead of writing them.
- **Verified output**: CI runs `docker compose config` on every example and brings up a real Postgres + Redis stack until both are healthy.

## Quick start

```bash
pipx install git+https://github.com/IvanowGG/dockup
dockup                  # the wizard writes ./<project>/docker-compose.yml + .env and starts it
```

## Installation

| Way | How |
| --- | --- |
| **pipx (recommended)** | `pipx install git+https://github.com/IvanowGG/dockup` |
| **Wheel from a release** | download `dockup-1.0.0-py3-none-any.whl` from [Releases](https://github.com/IvanowGG/dockup/releases), then `pipx install dockup-1.0.0-py3-none-any.whl` |
| **pip** | `pip install git+https://github.com/IvanowGG/dockup` |
| **From source** | `git clone https://github.com/IvanowGG/dockup && cd dockup && pip install -e .` |

Requirements: Python 3.10+ and Docker with the Compose plugin (only needed to start the stack).

## Usage

### Interactive

```console
$ dockup
```

Pick services by number or key (`1 2`, `paper velocity`), then answer the questions. At the end dockup writes `./<project>/docker-compose.yml` and `./<project>/.env`, shows the next steps and runs `docker compose up -d`.

### From an answers file

```yaml
# examples/webapp.yml
project: shop
domain: shop.example.com
services:
  node:
    app_dir: ./app
    start: node server.js
  postgres:
    user: shop
    database: shop        # password omitted: generated
  redis: {}
  npm: {}
```

```console
$ dockup --config examples/webapp.yml --dry-run     # print the files
$ dockup --config examples/webapp.yml               # write ./shop/ and start it
```

<img src="docs/screenshots/dryrun.png" alt="dockup --dry-run printing the generated compose file and .env" width="760" />

### Answers reference

| Service | Key | Ports (default) | Settings |
| --- | --- | --- | --- |
| Minecraft Paper | `paper` | `game` 25565, `rcon` 25575 (local) | `version` (LATEST), `memory` (2G), `motd`, `online_mode` (true), `rcon_password` |
| Velocity proxy | `velocity` | `proxy` 25577 | `memory` (512M) |
| Node.js app | `node` | `http` 3000 | `app_dir` (./app), `start` (npm start) |
| Uptime Kuma | `uptime-kuma` | `http` 3001 | – |
| Nginx Proxy Manager | `npm` | `http` 80, `https` 443, `admin` 81 | – |
| PostgreSQL | `postgres` | `db` 5432 (local) | `user`, `database`, `password` |
| MariaDB | `mariadb` | `db` 3306 (local) | `user`, `database`, `password`, `root_password` |
| Redis | `redis` | `redis` 6379 (local) | `password` |
| Portainer CE | `portainer` | `https` 9443 | – |

Ports are set with `port: 1234` (single-port services) or `ports: {name: 1234}`. Top-level keys: `project` (required), `services` (required, a mapping or a list of keys), `domain`, `timezone` (UTC). Empty passwords are generated.

### Options

| Option | Description |
| --- | --- |
| `-c, --config FILE` | Answers file; no questions are asked |
| `-o, --output DIR` | Where to write the files (default `./<project>`) |
| `--dry-run` | Print the files instead of writing them |
| `--no-start` | Write the files but don't run `docker compose up -d` |
| `--force` | Overwrite existing files |
| `--skip-port-check` | Don't check that host ports are free |
| `--save-answers FILE` | Save the wizard's answers as YAML to reuse later |
| `-y, --yes` | Don't ask for confirmation before writing |
| `list` | Show the available services |

Exit codes: `2` invalid answers, `3` a port is busy, `4` files already exist, `5` Docker Compose not found.

## Screenshots

| | |
| --- | --- |
| ![dockup list](docs/screenshots/list.png) | ![dry run](docs/screenshots/dryrun.png) |
| `dockup list` | `dockup --config … --dry-run` |

## Architecture

```
src/dockup/
├── catalog.py    # the services: image, ports, volumes, questions, notes
├── plan.py       # validates answers (from the wizard or YAML), fills defaults, generates passwords
├── generate.py   # Plan -> docker-compose.yml + .env + next-step notes
├── wizard.py     # interactive questions (Rich), with an Asker protocol so tests can script answers
├── system.py     # port checks, writing files, running docker compose
└── cli.py        # argparse entry point
```

## Development & tests

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q        # generator for every service, validation errors, port checks, CLI, scripted wizard
```

## Roadmap

- More services (Vaultwarden, Gitea, Jellyfin, Plausible)
- `dockup add <service>` to extend an existing stack
- Optional Caddy reverse proxy with automatic HTTPS

## License

[MIT](LICENSE) © Ivailo Ivanov. Using the Minecraft Paper service means you accept the [Minecraft EULA](https://www.minecraft.net/en-us/eula).
