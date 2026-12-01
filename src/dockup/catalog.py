"""The services dockup knows how to set up."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Port:
    name: str
    container: int
    host: int
    protocol: str = "tcp"
    # Bind to 127.0.0.1 by default (databases should not be exposed to the internet).
    local_only: bool = False


@dataclass(frozen=True)
class Question:
    """An extra per-service setting. kind: text | password | memory | choice | bool."""

    key: str
    prompt: str
    kind: str = "text"
    default: str = ""
    choices: tuple[str, ...] = ()
    help: str = ""


@dataclass(frozen=True)
class Service:
    key: str
    name: str
    description: str
    image: str
    ports: tuple[Port, ...]
    questions: tuple[Question, ...] = ()
    volumes: tuple[str, ...] = ()
    web: bool = False  # has a web UI that is worth putting behind a domain
    category: str = "app"
    notes: tuple[str, ...] = field(default_factory=tuple)


MEMORY = Question("memory", "Memory for the JVM", "memory", "2G", help="e.g. 1G, 2G, 4096M")

CATALOG: dict[str, Service] = {
    s.key: s
    for s in [
        Service(
            key="paper",
            name="Minecraft Paper",
            description="Minecraft Java server running Paper (itzg/minecraft-server)",
            image="itzg/minecraft-server:java21",
            ports=(Port("game", 25565, 25565), Port("rcon", 25575, 25575, local_only=True)),
            questions=(
                Question("version", "Minecraft version", default="LATEST"),
                MEMORY,
                Question("motd", "Message of the day", default="A dockup Minecraft server"),
                Question("online_mode", "Online mode (verify accounts with Mojang)", "bool", "true"),
                Question("rcon_password", "RCON password", "password"),
            ),
            volumes=("./data/paper:/data",),
            category="games",
            notes=("Accepting the Minecraft EULA is required: dockup sets EULA=TRUE, which means you accept it.",),
        ),
        Service(
            key="velocity",
            name="Velocity proxy",
            description="Minecraft proxy to join several servers (itzg/mc-proxy)",
            image="itzg/mc-proxy:java21",
            ports=(Port("proxy", 25577, 25577),),
            questions=(Question("memory", "Memory for the JVM", "memory", "512M", help="e.g. 512M, 1G"),),
            volumes=("./data/velocity:/server",),
            category="games",
            notes=("Set player-info-forwarding in velocity.toml and the forwarding secret on each backend server.",),
        ),
        Service(
            key="node",
            name="Node.js app",
            description="Runs your Node.js app from a local folder (npm ci && npm start)",
            image="node:22-alpine",
            ports=(Port("http", 3000, 3000),),
            questions=(
                Question("app_dir", "Path to the app folder (with package.json)", default="./app"),
                Question("start", "Start command", default="npm start"),
            ),
            web=True,
        ),
        Service(
            key="uptime-kuma",
            name="Uptime Kuma",
            description="Self-hosted uptime monitoring with a status page",
            image="louislam/uptime-kuma:1",
            ports=(Port("http", 3001, 3001),),
            volumes=("./data/uptime-kuma:/app/data",),
            web=True,
            category="tools",
        ),
        Service(
            key="npm",
            name="Nginx Proxy Manager",
            description="Reverse proxy with free Let's Encrypt certificates and a web UI",
            image="jc21/nginx-proxy-manager:latest",
            ports=(Port("http", 80, 80), Port("https", 443, 443), Port("admin", 81, 81)),
            volumes=("./data/npm:/data", "./data/letsencrypt:/etc/letsencrypt"),
            web=True,
            category="tools",
            notes=("First login: admin@example.com / changeme (you are asked to change it).",),
        ),
        Service(
            key="postgres",
            name="PostgreSQL",
            description="PostgreSQL database with a health check",
            image="postgres:17-alpine",
            ports=(Port("db", 5432, 5432, local_only=True),),
            questions=(
                Question("user", "Database user", default="app"),
                Question("database", "Database name", default="app"),
                Question("password", "Database password", "password"),
            ),
            volumes=("./data/postgres:/var/lib/postgresql/data",),
            category="databases",
        ),
        Service(
            key="mariadb",
            name="MariaDB",
            description="MariaDB (MySQL-compatible) database",
            image="mariadb:11",
            ports=(Port("db", 3306, 3306, local_only=True),),
            questions=(
                Question("user", "Database user", default="app"),
                Question("database", "Database name", default="app"),
                Question("password", "Database password", "password"),
                Question("root_password", "Root password", "password"),
            ),
            volumes=("./data/mariadb:/var/lib/mysql",),
            category="databases",
        ),
        Service(
            key="redis",
            name="Redis",
            description="Redis with a password and append-only persistence",
            image="redis:7-alpine",
            ports=(Port("redis", 6379, 6379, local_only=True),),
            questions=(Question("password", "Redis password", "password"),),
            volumes=("./data/redis:/data",),
            category="databases",
        ),
        Service(
            key="portainer",
            name="Portainer CE",
            description="Web UI to manage Docker containers",
            image="portainer/portainer-ce:latest",
            ports=(Port("https", 9443, 9443),),
            volumes=("/var/run/docker.sock:/var/run/docker.sock", "./data/portainer:/data"),
            web=True,
            category="tools",
            notes=("Portainer gets access to the Docker socket, which is root-equivalent on the host.",),
        ),
    ]
}


def get(key: str) -> Service:
    try:
        return CATALOG[key]
    except KeyError:
        raise KeyError(f"unknown service {key!r}; choose from: {', '.join(CATALOG)}") from None
