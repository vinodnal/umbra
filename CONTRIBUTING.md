# Contributing to Umbra

Thank you for your interest in contributing to Umbra!  All contributions —
bug reports, feature requests, documentation improvements, and pull requests —
are welcome.

---

## Code of Conduct

Be respectful and constructive.  We follow the
[Contributor Covenant v2.1](https://www.contributor-covenant.org/version/2/1/code_of_conduct/).

---

## Reporting Bugs

Before opening an issue, check the existing [issues](../../issues) to avoid
duplicates.  When filing a bug:

1. Use the **Bug Report** issue template.
2. Include the Umbra version (`umbra --version`), OS, and Python version.
3. Attach sanitised logs (structured JSON preferred).
4. Describe the **minimal steps to reproduce**.

---

## Requesting Features

Open a [Feature Request](../../issues/new?template=feature_request.md) and
describe:

- The problem you are trying to solve.
- Your proposed solution.
- Any alternatives you considered.

If you want to implement the feature yourself, indicate that in the issue so
we can assign it before you start work.

---

## Branch Strategy

| Branch | Purpose |
|--------|---------|
| `main` | Stable, releasable code. **Never commit directly.** |
| `dev` | Integration branch — all work merges here first. |
| `feat/*`, `fix/*`, etc. | Short-lived topic branches cut from `dev`. |

The usual flow:

```
feat/my-feature  →  dev  →  (PR)  →  main
```

---

## Development Workflow

### Fork & clone

```bash
git clone https://github.com/<your-fork>/umbra.git
cd umbra
git checkout dev          # always start from dev
uv sync
pnpm install              # install Node deps for umbra-web
pnpm add -g pm2           # install PM2 for dev-stack process management
uv run umbra dev setup    # generates keys, installs pre-commit hooks (including commit-msg)
```

> `umbra dev setup` runs `pre-commit install --install-hooks` **and**
> `pre-commit install --hook-type commit-msg` automatically — no manual step needed.

### Create a topic branch from dev

```bash
git checkout dev
git pull origin dev
git checkout -b feat/my-awesome-feature
# or
git checkout -b fix/issue-42
```

Branch naming conventions:

| Prefix | When to use |
|--------|-------------|
| `feat/` | New feature |
| `fix/` | Bug fix |
| `refactor/` | Code change with no behaviour change |
| `docs/` | Documentation only |
| `test/` | Tests only |
| `chore/` | Tooling, deps, CI |

### Make your changes

- Follow the code style section below.
- Add or update tests for every behaviour change.
- Update `PROGRESS.md` if you complete a tracked task.
- Keep commits small and atomic.
- Pre-commit hooks run ruff and mypy automatically on every commit.

### Run the full test + lint suite

```bash
uv run umbra dev lint          # ruff check + format (use --fix to auto-fix)
uv run umbra dev typecheck     # mypy (Python) + tsc (TypeScript)
uv run umbra dev test --unit   # all unit tests
```

All three commands must exit with `0` before submitting a PR.

### Submit a Pull Request

**Topic branch → `dev`:**
1. Push your topic branch and open a PR targeting `dev`.
2. Ensure all CI checks pass and get a review.
3. Squash-merge into `dev`.

**`dev` → `main` (release):**
1. Open a PR from `dev` to `main`.
2. All CI checks must be green.
3. A maintainer reviews and merges (no squash — preserve history).

---

## Code Style

- **Python 3.12+** — use modern syntax (`match`, `X | Y` union types, etc.).
- **Line length:** 100 characters (enforced by ruff).
- **Formatter:** `ruff format` (do not use black).
- **Linter:** `ruff check` — zero warnings required.
- **Type checker:** `mypy --strict` — fully annotated public APIs.
- **Async:** `anyio` only — never import `asyncio` directly in transport or
  protocol code (only in low-level glue where required).
- **Logging:** `structlog` — never use `print()` or stdlib `logging` directly.
- **Errors:** subclass `UmbraError` from `umbra.common.errors`.
- **Config:** Pydantic v2 `BaseModel` with validators; no bare `dict` configs.

Docstrings are encouraged but not mandatory for internal/private functions.
Public API functions and classes should have short numpy-style docstrings.

---

## Testing Guidelines

- Tests live under `tests/unit/` (no network) and `tests/integration/`.
- Use `pytest-asyncio` (`asyncio_mode = "auto"` is already set).
- Use `hypothesis` for property-based tests on crypto/framing/encoding code.
- Target ≥90 % branch coverage for new code (`--cov` flag).
- Do not mock the `anyio` transport layer — use real in-process connections.

---

## Adding a Transport

See [docs/development.md](docs/development.md#writing-a-new-transport) for
the full walkthrough.  Short checklist:

- [ ] Implements `umbra.core.transport.Transport` protocol exactly.
- [ ] Registered via `umbra.transports` entry point.
- [ ] Has `pyproject.toml` with correct `umbra-core` dependency.
- [ ] Lazy-imports optional third-party libs with a helpful `TransportError`.
- [ ] Includes unit tests with a loopback pair fixture.
- [ ] Listed in `README.md` transport table.

---

## Commit Messages

All commits **must** follow [Conventional Commits v1.0](https://www.conventionalcommits.org/).
This is enforced by a `commit-msg` pre-commit hook (commitizen) and validated again in
CI for every pull request.

### Format

```
<type>(<scope>): <short description>      ← subject, max 72 chars

[optional body — wrap at 100 chars]

[optional footer(s)]
```

### Types

| Type       | When to use                                         | Changelog section |
|------------|-----------------------------------------------------|-------------------|
| `feat`     | New user-visible feature                            | **Added**         |
| `fix`      | Bug fix                                             | **Fixed**         |
| `perf`     | Performance improvement                             | **Changed**       |
| `refactor` | Code change with no behaviour change                | **Changed**       |
| `docs`     | Documentation only                                  | **Documentation** |
| `revert`   | Reverts a previous commit                           | **Reverted**      |
| `test`     | Tests only — _not_ shown in changelog               | —                 |
| `chore`    | Tooling, deps, CI — _not_ shown in changelog        | —                 |
| `build`    | Build system changes — _not_ shown in changelog     | —                 |
| `ci`       | CI/CD changes — _not_ shown in changelog            | —                 |
| `style`    | Formatting/whitespace — _not_ shown in changelog    | —                 |

### Scopes (optional but encouraged)

Use the package/area name as the scope:
`common`, `core`, `client`, `server`, `transport-raw`, `transport-dns`,
`transport-webrtc`, `transport-social`, `cli`, `api`, `web`, `docker`, `ci`.

### Breaking changes

Append `!` to the type **or** add a `BREAKING CHANGE:` footer:

```
feat(core)!: replace Noise IK with TLS 1.3

BREAKING CHANGE: Existing key pairs are no longer compatible.
                 Run `umbra keygen` to create new keys.
```

Breaking changes always appear in the changelog regardless of type.

### Examples

```
feat(transport-dns): implement HELO handshake and session tokens
fix(core): handle yamux window exhaustion under high load (#42)
refactor(client): simplify SOCKS5 handshake state machine
docs: add WebRTC transport configuration guide
chore(deps): bump anyio from 4.3 to 4.5
ci: parallelize unit and integration test jobs
```

### Interactive helper

Not sure about the format? Run the commitizen helper:

```bash
uv run cz commit
```

This prompts you through type, scope, subject, body, and breaking-change fields.

---

## Release Process

Releases are **fully automated** — maintainers trigger a single GitHub Actions workflow.
No manual version editing or changelog authoring required.

### Overview

```
feat/fix commits on dev
        │
        ▼
  Bump Version workflow (manual trigger)
        │  runs: cz bump → git-cliff → amend + tag → push
        │
        ▼
   Tag pushed to dev (e.g. v0.2.0)
        │
        ▼
  Release workflow (tag-triggered)
        │  runs: tests → build packages → GitHub Release
        │
        ▼
  GitHub Release published with packages + release notes
        │
        ▼
  Open PR: dev → main  (merge to keep main = latest stable)
```

### Step-by-step for maintainers

1. **Ensure `dev` is clean and all CI is green.**

2. **Trigger the Bump Version workflow** via GitHub Actions → *Bump Version* →
   *Run workflow*:
   - Leave *increment* blank to auto-detect from unreleased commits (recommended).
   - Or choose `PATCH`, `MINOR`, or `MAJOR` to force a specific bump.
   - Optionally set a `prerelease` identifier (`alpha`, `beta`, `rc`).

   The workflow will:
   - Run `cz bump` to update all `version` fields across all `pyproject.toml` files.
   - Run `git-cliff` to regenerate `CHANGELOG.md` from the full commit history.
   - Amend the bump commit with the updated changelog and re-tag.
   - Push the commit + tag to `dev`.

3. **The Release workflow fires automatically** when the tag is pushed.
   It runs unit tests, builds all packages, generates release notes for this
   version only, and creates a GitHub Release with the built `.whl`/`.tar.gz`
   artifacts attached.

4. **Merge `dev` → `main`** via a PR once the release looks good.

### Local bump (maintainers only)

If you need to bump locally (e.g., testing the tooling):

```bash
git checkout dev
git pull --rebase origin dev

# Auto-detect bump from commits:
uv run cz bump --yes

# Force a specific increment:
uv run cz bump --increment MINOR --yes

# Pre-release:
uv run cz bump --prerelease rc --yes

# Preview without committing:
uv run cz bump --dry-run
```

After bumping locally, regenerate the full changelog:

```bash
uv run git-cliff --output CHANGELOG.md
git add CHANGELOG.md
git commit --amend --no-edit
git tag -f "$(uv run cz version --project | sed 's/^/v/')"
git push origin dev --follow-tags --force-with-lease
```

### Version scheme

| Condition | Bump |
|-----------|------|
| Commits contain `feat` | MINOR |
| Commits contain only `fix`/`perf`/`refactor` | PATCH |
| Any commit has `!` or `BREAKING CHANGE` footer | MINOR (while `major_version_zero = true`) |
| First stable: set manually to `1.0.0` | MAJOR |

> **Note:** `major_version_zero = true` is set in `[tool.commitizen]` — this means breaking
> changes bump MINOR (not MAJOR) while the project is still in `0.x`. Remove that setting
> when the project reaches `1.0.0`.

---

## License

By contributing you agree that your contributions will be licensed under
**GPL-3.0-only** (the project license).
