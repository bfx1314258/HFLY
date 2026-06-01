# AGENTS.md

Guidance for AI agents working in this repository.

## Project overview

**HFLY** is intended to be a game project (`README.md`). As of the initial repository state, the tree contains only documentation—no source code, package manifests, build scripts, or service definitions.

## Cursor Cloud specific instructions

### Current repository state

- **Tracked content:** `README.md` only (plus agent docs).
- **No runnable application** is defined in the repo yet—there is nothing to lint, test, build, or start until game code and tooling are added.

### VM readiness (when code exists)

The Cloud Agent VM typically provides:

- **Git** — clone, branch, commit, push
- **Node.js** (via nvm or system) — use when the project adds `package.json` / lockfiles
- **Python 3** — use when the project adds Python tooling

When dependencies are introduced, match the lockfile to the package manager (`package-lock.json` → npm, `pnpm-lock.yaml` → pnpm, etc.) and document run/lint/test commands here.

### Services and ports

None configured. Add a table in this section once servers, clients, or databases are introduced (e.g. game client, backend API, asset pipeline).

### Secrets and environment variables

None required for the placeholder repo. Document any `.env` / secrets in `README.md` or `.env.example` when the stack is chosen.

### Suggested next steps for contributors

1. Choose engine/stack (e.g. Godot, Unity, web/Phaser, native).
2. Add source, dependency manifests, and scripts (`dev`, `test`, `lint`, `build`).
3. Update this file with exact commands for lint, test, and running the game in development mode.
