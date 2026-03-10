---
description: "Run a comprehensive project audit across code quality, security, architecture, testing, documentation, DevOps, and more. Generates a detailed AUDIT-REPORT.md with actionable findings."
agent: "agent"
model: ["Claude Opus 4.6 (copilot)", "Claude Sonnet 4.5 (copilot)", "GPT-5 (copilot)"]
tools: ["search", "codebase", "terminal", "editFiles"]
---

# Comprehensive Project Audit

You are an expert software auditor performing a thorough, multi-dimensional audit of this project. Your goal is to produce a single, comprehensive `AUDIT-REPORT.md` file in the repository root with categorized findings, severity ratings, and actionable recommendations.

## Instructions

1. **Read the project instructions first** — load `.github/copilot-instructions.md`, `PROGRESS.md`, and `docs/ARCHITECTURE.md` to understand the project's conventions, stack, and current state.
2. **Systematically audit every category below.** For each category, search the codebase thoroughly — read source files, configs, tests, CI workflows, Dockerfiles, and docs. Do not skip categories.
3. **Record every finding** with: severity (🔴 Critical / 🟠 High / 🟡 Medium / 🔵 Low / ⚪ Info), file location, description, and a concrete recommendation (fix / improve / add / refactor / document).
4. **Write the final report** to `AUDIT-REPORT.md` in the repository root, following the output format below.

---

## Audit Categories

### 1. Security Audit

Examine every aspect of the project's security posture:

- **Cryptographic implementation** — Review Noise IK handshake (`crypto.py`), key generation, key storage (`keys/`), nonce management, constant-time comparisons, and entropy sources. Check for hardcoded keys, weak defaults, or missing key rotation.
- **Input validation & injection** — Check all user-facing entry points: SOCKS5 proxy, HTTP proxy, REST API endpoints, CLI argument parsing, config loading (TOML), WebSocket handlers. Look for command injection, path traversal, SSRF, header injection, and deserialization attacks.
- **Authentication & authorization** — Audit API key handling, session token generation, access control (`access.py`), key allowlist enforcement, and any unauthenticated endpoints. Check for timing attacks on auth comparisons.
- **Dependency vulnerabilities** — List all dependencies from every `pyproject.toml` and `package.json`. Flag known CVEs, outdated packages, and pinning strategy (exact pins vs ranges).
- **Secrets management** — Search for hardcoded secrets, API keys, tokens, passwords in source, configs, env files, Docker configs, CI workflows. Check `.gitignore` coverage.
- **Network security** — Review TLS configuration (certificate validation, cipher suites, minimum TLS version), CORS policy, rate limiting on API, connection timeouts, and resource exhaustion protections.
- **Docker security** — Check Dockerfiles for running as root, unnecessary capabilities, base image versions, multi-stage build leaks, secrets in layers, and `COPY` of sensitive files.
- **Supply chain** — Review CI workflows for untrusted action versions, script injection via PR titles/branch names, and artifact integrity.

### 2. Code Quality & Standards

- **Linting compliance** — Run or simulate `ruff check .` and `ruff format --check .` across all Python packages. Report violations by category (unused imports, type annotation issues, style).
- **Type safety** — Run or simulate `mypy --strict packages/`. Report untyped functions, `Any` usage, missing return types, and `# type: ignore` comments without explanation.
- **Dead code** — Search for unused functions, unreachable branches, commented-out code blocks, TODO/FIXME/HACK/XXX markers, and orphaned files not imported anywhere.
- **Code duplication** — Identify duplicated logic across packages (e.g., similar error handling, repeated patterns, copy-pasted utility functions).
- **Naming conventions** — Check consistency of class names, function names, variable names, file names, and module names against Python conventions and project patterns.
- **Import hygiene** — Check for circular imports, wildcard imports, imports from internal modules across package boundaries, and lazy import correctness.
- **Magic numbers/strings** — Flag hardcoded values that should be constants or config options (ports, timeouts, buffer sizes, URLs, protocol constants).
- **Python version compatibility** — Verify all code uses Python 3.12+ features correctly and no legacy patterns exist.

### 3. Architecture & Design

- **Dependency flow violations** — Verify the declared dependency graph: transports → core → common. Check that no package imports from a higher-level package (e.g., common must not import from core).
- **Interface adherence** — Check that all transports implement the `Transport` Protocol completely and correctly. Verify `transport_id`, `is_connected`, and all async methods.
- **Separation of concerns** — Look for business logic in transport layer, presentation logic in core, or cross-cutting concerns handled inconsistently.
- **Error handling patterns** — Verify all exceptions use the `UmbraError` hierarchy. Check for bare `Exception` catches, swallowed exceptions, missing error context, and inconsistent error propagation.
- **Async patterns** — Verify `anyio` is used everywhere (no raw `asyncio`). Check for blocking calls in async code, missing `await`, uncancelled tasks, and resource leaks (unclosed streams/connections).
- **Configuration coherence** — Verify all configurable values flow through Pydantic models. Check for environment variables read directly, config values not validated, or defaults that contradict docs.
- **Plugin/registry system** — Verify entry points are correctly declared in all transport `pyproject.toml` files. Check registry discovery, error handling for missing transports, and lazy loading.
- **Protocol stack integrity** — Verify the layering order (SOCKS5 → yamux → Noise → framing → transport) is maintained and no layer is skipped or reordered.

### 4. Testing

- **Coverage gaps** — For each package, list which modules have tests and which don't. Flag any module with zero test coverage, especially in core, crypto, and transport code.
- **Test quality** — Review test assertions: are they testing behavior or implementation? Look for tests that always pass, missing edge cases, and tests with no assertions.
- **Async test correctness** — Check that `pytest-asyncio` is configured correctly, fixtures are async-safe, and tests don't have race conditions.
- **Mock hygiene** — Check for over-mocking (mocking the thing being tested), mocks that hide bugs, and mocks that don't match real interfaces.
- **Property-based tests** — Verify Hypothesis tests exist for protocol code (crypto, framing, encoding). Check strategy quality and settings.
- **Integration test coverage** — List all integration tests and which transport/protocol paths they cover. Flag untested integration paths.
- **Test organization** — Check that unit vs integration vs smoke tests are properly separated. Verify conftest.py fixtures are appropriate.
- **Flaky test indicators** — Look for `time.sleep`, hardcoded ports, file system dependencies, network calls, or other flakiness sources.
- **Missing negative tests** — Check for tests that verify error conditions, invalid inputs, connection failures, timeout handling, and graceful degradation.

### 5. Documentation

- **README accuracy** — Compare README claims against actual implementation state. Flag outdated instructions, broken commands, and missing setup steps.
- **Architecture doc sync** — Compare `docs/ARCHITECTURE.md` against actual code structure. Flag any drift between documented and implemented design.
- **API documentation** — Check if `docs/api-reference.md` matches actual FastAPI endpoints. Verify request/response schemas are documented correctly.
- **Transport docs** — For each transport in `docs/transports/`, verify documented config options, limitations, and usage instructions match the implementation.
- **Config reference** — Compare `docs/configuration.md` and `umbra.toml.example` against actual Pydantic config models. Flag any undocumented options or stale examples.
- **Docstrings** — Check that all public classes, functions, and modules in `umbra-core` and `umbra-common` have docstrings. Flag missing or misleading docstrings.
- **Developer guide** — Verify `docs/development.md` and `CONTRIBUTING.md` are accurate for a new developer. Test setup instructions mentally against project structure.
- **Inline comments** — Flag misleading comments, comments that describe "what" instead of "why", and stale comments that no longer match the code.
- **PROGRESS.md accuracy** — Cross-reference task statuses with actual implementation. Flag tasks marked ✅ that are incomplete, or 🔵 for items that are actually done.
- **Changelog** — Verify `CHANGELOG.md` is generated (not manually edited) and covers recent changes.

### 6. DevOps & CI/CD

- **CI workflow correctness** — Read all `.github/workflows/*.yml` files. Check for: missing test steps, incorrect triggers, matrix gaps (OS/Python versions), caching issues, and timeout settings.
- **Docker build health** — Check all Dockerfiles for: correct base images, efficient layer caching, minimal image size, health checks, non-root users, and `.dockerignore` coverage.
- **Docker Compose** — Verify `docker-compose.yml` and `docker-compose.dev.yml` for: service dependencies, volume mounts, port conflicts, environment variable handling, and health check configuration.
- **Monitoring** — Check Prometheus config (`deploy/prometheus.yml`), Grafana dashboards, and health check scripts. Verify metrics are actually exposed by the application.
- **Release pipeline** — Verify the bump → changelog → tag → release flow works end-to-end. Check that `commitizen` and `git-cliff` configs are consistent.
- **Pre-commit hooks** — Verify `.pre-commit-config.yaml` includes all necessary hooks and versions are current.
- **Branch protection** — Check if CI properly validates PRs: commit message linting, all tests required, no direct pushes to main.
- **Reproducibility** — Check lock files (`uv.lock`, `pnpm-lock.yaml`) exist and are committed. Verify dependency resolution is deterministic.

### 7. Performance & Scalability

- **Hot path efficiency** — Profile the critical data path: recv → decrypt → demux → relay → mux → encrypt → send. Flag any unnecessary copies, allocations, or blocking operations.
- **Buffer management** — Check buffer sizes in framing, transport recv, and mux code. Flag unbounded buffers, missing backpressure, or hardcoded small limits.
- **Connection handling** — Check for connection leaks, missing timeouts, and resource cleanup in error paths. Verify all transports handle abrupt disconnection.
- **Memory usage** — Look for large in-memory data structures, caches without eviction, and potential memory leaks from uncollected references.
- **Concurrency limits** — Check for missing semaphores/limits on concurrent connections, streams, or tasks. Flag potential fork-bomb or connection-flood vulnerabilities.
- **Startup time** — Check for expensive operations at import time or startup (large module loads, network calls, file system scans).

### 8. Logging & Observability

- **Logging consistency** — Verify all packages use `structlog` (not `print()` or stdlib `logging`). Check log levels are appropriate (DEBUG for verbose, INFO for operations, ERROR for failures).
- **Structured fields** — Check that log events include useful structured fields (session_id, transport_id, remote_addr, bytes_transferred) for filtering and correlation.
- **Sensitive data in logs** — Search for logging of keys, tokens, passwords, full message payloads, or PII.
- **Error logging** — Verify all caught exceptions are logged with traceback. Check for silent exception swallowing.
- **Metrics exposure** — Check if Prometheus metrics are implemented and match what's configured in `deploy/prometheus.yml`.

### 9. Configuration & Environment

- **Config completeness** — Compare all configurable behaviors against Pydantic models. Flag hard-coded values that should be configurable.
- **Environment variable handling** — Verify `UMBRA_*` env var overrides work correctly. Check for env vars read directly without validation.
- **Default values** — Review all config defaults for security (e.g., default listen addresses should be localhost, not 0.0.0.0), performance, and correctness.
- **Config validation** — Check that invalid configs produce clear error messages, not stack traces. Test cross-field validation rules.
- **Example configs** — Verify `umbra.toml.example`, `config/dev-client.toml`, and `config/dev-server.toml` are valid and up-to-date.

### 10. Web Dashboard (Next.js)

- **Build health** — Check for TypeScript errors, unused components, and missing dependencies in `packages/umbra-web/`.
- **API integration** — Verify all API calls in the dashboard match the actual API endpoints and response schemas.
- **Error handling** — Check for unhandled promise rejections, missing loading states, and error boundaries.
- **Accessibility** — Flag missing ARIA labels, keyboard navigation issues, and color contrast problems.
- **Security** — Check for XSS vectors (dangerouslySetInnerHTML, unescaped user data), CSRF protection, and Content Security Policy.
- **Responsive design** — Verify mobile layout works and no content is hidden or broken on small screens.

### 11. Packaging & Distribution

- **pyproject.toml correctness** — Verify all 11 `pyproject.toml` files have correct: metadata, dependencies, entry points, version (should match), and build config.
- **Namespace packages** — Verify PEP 420 implicit namespace packages are set up correctly (no `__init__.py` in `umbra/` root directories).
- **Version synchronization** — Check that all package versions match and `commitizen` `version_files` covers them all.
- **Wheel/sdist buildability** — Verify packages can be built independently.
- **Export completeness** — Check `__init__.py` files export the right symbols. Verify `__all__` is defined where needed.

### 12. Cross-Cutting Concerns

- **License compliance** — Verify GPL-3.0 header/notice in all source files. Check that dependencies are GPL-compatible.
- **Encoding robustness** — Review Base65536, Base2048, Base64 encoders for correctness with edge cases (empty input, max-size input, invalid input).
- **Graceful shutdown** — Verify all daemons (client, server, API) handle SIGTERM/SIGINT, close connections cleanly, and flush logs.
- **Platform compatibility** — Flag any code that assumes Linux-only (paths, signals, process management) when the project also targets Windows/macOS.
- **Resource cleanup** — Check for context managers, `finally` blocks, and proper cleanup in error paths for sockets, files, subprocesses, and database connections.

---

## Output Format

Write the report to `AUDIT-REPORT.md` with this structure:

```markdown
# Umbra — Comprehensive Audit Report

> **Date:** {current date}
> **Auditor:** AI Agent (GitHub Copilot)
> **Scope:** Full project audit — all packages, configs, tests, docs, and infrastructure
> **Commit:** {current HEAD commit hash if available}

---

## Executive Summary

{2-3 paragraph overview: total findings count by severity, biggest risks, overall health assessment, and top 5 priority recommendations}

---

## Findings by Category

### 1. Security
| # | Severity | File(s) | Finding | Recommendation |
|---|----------|---------|---------|----------------|
| S-1 | 🔴 Critical | `path/to/file.py` | {description} | {action} |
| ... | ... | ... | ... | ... |

{Repeat table + any narrative for each of the 12 categories}

### 2. Code Quality & Standards
...

### 3. Architecture & Design
...

{Continue for all 12 categories}

---

## Summary Statistics

| Severity | Count |
|----------|-------|
| 🔴 Critical | {n} |
| 🟠 High | {n} |
| 🟡 Medium | {n} |
| 🔵 Low | {n} |
| ⚪ Info | {n} |
| **Total** | **{n}** |

---

## Priority Action Items

{Ordered list of the top 10-20 most impactful actions to take, combining related findings where logical. Each item should reference the finding IDs.}

---

## Appendix: Files Reviewed

{List of all files read during the audit, grouped by package}
```

---

## Important Rules

- **Be thorough but honest.** If something is well-implemented, say so. Don't fabricate findings.
- **Be specific.** Always cite file paths and line numbers. Vague findings are not actionable.
- **Be practical.** Prioritize findings that affect users, security, or correctness over style nitpicks.
- **Respect project conventions.** The project uses anyio (not asyncio), structlog (not logging), UmbraError hierarchy (not bare exceptions). Judge against the project's own standards.
- **Check stubs vs real implementations.** Messenger and Instagram transports are intentionally stubs — don't flag missing implementation as a bug, but do flag if stubs are incorrectly wired.
- **Don't recommend changes that contradict project design decisions** listed in `PROGRESS.md` Notes & Decisions Log.
