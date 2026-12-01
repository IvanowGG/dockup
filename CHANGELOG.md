# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-01

### Added
- Interactive wizard (Rich) with defaults, validation and retries for every question.
- Services: Minecraft Paper, Velocity, Node.js app, Uptime Kuma, Nginx Proxy Manager, PostgreSQL, MariaDB, Redis, Portainer.
- Generated `docker-compose.yml` + `.env` with secrets only in `.env`, local-only database ports, health checks and restart policies.
- Password generation, host port checks with suggestions, duplicate port detection.
- Non-interactive `--config answers.yml`, `--dry-run`, `--no-start`, `--force`, `--save-answers`, `list`.
- Runs `docker compose up -d` (or `docker-compose`) when done.
- CI validates every example with `docker compose config` and starts a real Postgres + Redis stack.
