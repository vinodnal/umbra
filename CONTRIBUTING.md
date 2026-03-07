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

## Development Workflow

### Fork & clone

```bash
git clone https://github.com/<your-fork>/umbra.git
cd umbra
uv sync
uv run pre-commit install --install-hooks
```

### Create a branch

```bash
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

### Run the full test + lint suite

```bash
uv run pytest tests/ -v
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict packages/
```

All four commands must exit with `0` before submitting a PR.

### Submit a Pull Request

1. Push your branch and open a PR against `main`.
2. Fill in the PR template (summary, related issue, testing notes).
3. Ensure all CI checks pass.
4. Request a review from a maintainer.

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

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <short description>

[optional body]

[optional footer(s)]
```

Examples:

```
feat(transport-dns): implement HELO handshake and session tokens
fix(core): handle yamux window exhaustion under high load
docs: add deployment guide
```

Allowed types: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `perf`, `ci`.

---

## Release Process

Releases are managed by maintainers:

1. Update `CHANGELOG.md` under `[Unreleased]`.
2. Bump version in all `pyproject.toml` files.
3. Tag: `git tag v0.x.y && git push --tags`.
4. CI publishes packages to PyPI and builds Docker images.

---

## License

By contributing you agree that your contributions will be licensed under
**GPL-3.0-only** (the project license).
