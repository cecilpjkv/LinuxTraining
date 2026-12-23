# LinuxTraining

Browser-based Linux system-engineer training and assessment platform: technicians fix intentionally broken servers
(isolated Docker labs) in a browser terminal; verification scripts grade the final server state. In *shifts* they do so
while tickets, live chats, monitoring alerts and the company owner compete for their attention ([docs/shifts.md](docs/shifts.md)).

Stack: FastAPI + SQLAlchemy + PostgreSQL (backend), React + Vite + xterm.js (frontend), Docker Engine (labs),
Docker Compose (the application itself).

## Install on a server (AlmaLinux 9/10)

**Step-by-step guide for any server: [docs/INSTALL.md](docs/INSTALL.md)** (from an empty server to a running
platform, plus updates, backups, HTTPS and troubleshooting).

The short version, as root on AlmaLinux / Rocky / RHEL 9 or 10 with access to this repository:

    dnf -y install git
    git clone git@github.com:cecilpjkv/LinuxTraining.git /opt/linuxtraining
    /opt/linuxtraining/deploy/install-almalinux.sh

Then open `http://SERVER-IP/` — technicians enter their name and e-mail; the administrator uses
*Administrator login* (user `admin`, password printed by the installer and kept in `/root/.lt-admin-password`).
Update later with `git -C /opt/linuxtraining pull && /opt/linuxtraining/deploy/install-almalinux.sh`.

## Layout

| Path | What |
|---|---|
| `backend/` | FastAPI app (`app/`), Alembic migrations, tests |
| `frontend/` | React + Vite app, served by nginx (which also proxies `/api` and `/ws`) |
| `scenarios/` | scenario packages: `scenario.yaml`, `setup.sh`, `verify.sh`, `score.yaml` |
| `images/` | Dockerfiles of the training lab images |
| `deploy/` | Docker Compose deployment |
| `scripts/` | `sync.sh` (copy the tree to the runtime host), `test.sh` (backend tests) |

## Status

- [x] Phase 1: structure, database (9 tables, Alembic), authentication (scrypt + JWT HttpOnly cookie), roles
- [x] Phase 2: scenario management, Docker labs, resource weights, concurrency limit
- [x] Phase 3: browser terminal (WebSocket + PTY), command logging
- [x] Phase 4: setup/verify scripts, scoring (MVP flow verified end to end: scripts/e2e_mvp.py)
- [x] Phase 5: attempt history, admin review, dashboard
- [x] Phase 6: cleanup, queue, timeouts, security hardening (docs/security.md)
- [x] 156 seeded scenarios: the 50 of spec 25, 50 more (system/security, web/TLS), 12 WordPress (easy to extra hard),
      10 more Linux, 10 DevOps (Docker/Compose, Git, Ansible), 11 Cloud hosting tasks (cache and log analysis,
      performance, WordPress debug/cron and cloning, Git and Node.js deployments, Docker PHP/MariaDB versions, APT
      updates on Debian, backups and restore, application users), 6 Compromise incident-response tasks (malware
      redirect / fake Cloudflare page, code injected into the app's own files, contact-form spam abuse, a file that
      reappears, files multiplying, a hidden CPU miner), 3 app-runtime tasks (a crash-looping Node.js service, a
      failing Python systemd service, a PM2 app that will not survive a reboot) and 4 more Linux/web tasks (PHP
      sessions not writable, stale code behind opcache, a read-only MariaDB, a broken login shell) — each proven:
      setup breaks it, the reference fix scores full
- [x] Multi-server labs (2-3 servers on one private network, a terminal tab per server) and labs that run containers
      themselves (`docker`/`docker compose` backed by Podman): 7 scenarios use two servers, 6 run Docker
- [x] 50 seeded scenarios (spec 25): 15 easy / 25 intermediate / 10 advanced, each proven in a real lab by
      `scripts/check-scenarios.sh` (setup breaks it, the reference fix scores full marks)

## Documentation

- `docs/INSTALL.md`: step-by-step installation on a new server (start here)
- `docs/admin.md`: administration & operations — install/update commands, the administrator account, backend CLI, backups
- `docs/deployment.md`: installation details (Docker, lab daemon, images, Compose, reverse proxy, HTTPS, admin, backups)
- `docs/scenarios.md`: writing scenarios (format, verify helpers, scoring, pitfalls)
- `docs/shifts.md`: the mock support desk (tickets, chats, alerts, owner), its modes, scoring and content
- `docs/security.md`: the security model

## Quick start (development host)

    cd deploy
    printf 'LT_DB_PASSWORD=%s\nLT_SECRET_KEY=%s\n' "$(openssl rand -hex 24)" "$(openssl rand -hex 32)" > .env
    docker compose up -d --build
    docker compose exec backend python -m app.cli create-admin admin   # asks for the password
    ../scripts/test.sh                                                 # backend tests (database linuxtraining_test)
