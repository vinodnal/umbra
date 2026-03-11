# Security

## Secret Provisioning

Umbra supports multiple transports that require authentication credentials (API
keys, passwords, access tokens).  **These secrets must never be committed to
source control.**  The `umbra.toml.example` file is the canonical configuration
template; copy it to `umbra.toml` and supply secrets exclusively through
environment variables as described below.

### Rule: all secrets via environment variables

Umbra reads configuration in this priority order (highest wins):

1. **Environment variables** — `UMBRA_<SECTION>__<KEY>=value`
2. `umbra.toml` — TOML config file
3. Built-in defaults

**Always provide secrets at level 1 (environment variables).**  Leave the
corresponding TOML keys commented out or set to empty strings so that no real
credential is ever stored in a file that might be committed.

The delimiter between the section name and the key name is a **double
underscore** (`__`).  Nesting is expressed with additional `__` separators.

---

### Secrets reference

The table below lists every configuration key that holds a secret, its TOML
path, and the corresponding environment variable to set instead.

| Secret | TOML path | Environment variable |
|--------|-----------|----------------------|
| REST API key | `[api]` → `api_key` | `UMBRA_API__API_KEY` |
| Messenger account password | `[transport.messenger]` → `password` | `UMBRA_TRANSPORT__MESSENGER__PASSWORD` |
| Instagram account password | `[transport.instagram]` → `password` | `UMBRA_TRANSPORT__INSTAGRAM__PASSWORD` |
| Twitter/X account username | `[transport.twitter]` → `username` | `UMBRA_TRANSPORT__TWITTER__USERNAME` |
| Twitter/X account email | `[transport.twitter]` → `email` | `UMBRA_TRANSPORT__TWITTER__EMAIL` |
| Twitter/X account password | `[transport.twitter]` → `password` | `UMBRA_TRANSPORT__TWITTER__PASSWORD` |

> **Note on transport names with hyphens:** Transport section names that
> contain hyphens (e.g. `raw-tcp`) cannot be addressed via environment
> variables.  Those sections contain no secrets, so this is not a concern.

---

### Example: setting secrets via environment variables

**Linux / macOS (shell)**

```bash
# REST API key
export UMBRA_API__API_KEY="<your-api-key>"

# Messenger credentials
export UMBRA_TRANSPORT__MESSENGER__PASSWORD="<messenger-password>"

# Instagram credentials
export UMBRA_TRANSPORT__INSTAGRAM__PASSWORD="<instagram-password>"

# Twitter/X credentials
export UMBRA_TRANSPORT__TWITTER__USERNAME="<twitter-username>"
export UMBRA_TRANSPORT__TWITTER__EMAIL="<twitter-email>"
export UMBRA_TRANSPORT__TWITTER__PASSWORD="<twitter-password>"
```

**Windows (PowerShell)**

```powershell
$env:UMBRA_API__API_KEY                     = "<your-api-key>"
$env:UMBRA_TRANSPORT__MESSENGER__PASSWORD   = "<messenger-password>"
$env:UMBRA_TRANSPORT__INSTAGRAM__PASSWORD   = "<instagram-password>"
$env:UMBRA_TRANSPORT__TWITTER__USERNAME     = "<twitter-username>"
$env:UMBRA_TRANSPORT__TWITTER__EMAIL        = "<twitter-email>"
$env:UMBRA_TRANSPORT__TWITTER__PASSWORD     = "<twitter-password>"
```

**Docker / docker-compose**

```yaml
# docker-compose.yml
services:
  umbra-server:
    environment:
      UMBRA_API__API_KEY: "${UMBRA_API__API_KEY}"
      UMBRA_TRANSPORT__MESSENGER__PASSWORD: "${UMBRA_TRANSPORT__MESSENGER__PASSWORD}"
      UMBRA_TRANSPORT__INSTAGRAM__PASSWORD: "${UMBRA_TRANSPORT__INSTAGRAM__PASSWORD}"
      UMBRA_TRANSPORT__TWITTER__USERNAME: "${UMBRA_TRANSPORT__TWITTER__USERNAME}"
      UMBRA_TRANSPORT__TWITTER__EMAIL: "${UMBRA_TRANSPORT__TWITTER__EMAIL}"
      UMBRA_TRANSPORT__TWITTER__PASSWORD: "${UMBRA_TRANSPORT__TWITTER__PASSWORD}"
```

Supply the actual values from a `.env` file (excluded from version control via
`.gitignore`) or a secrets manager such as Docker Secrets, HashiCorp Vault, or
your CI/CD platform's secret store.

---

### Template

`umbra.toml.example` is the reference configuration template.  It contains
placeholder comments showing where each secret would go and explicitly instructs
operators to use environment variables instead of hardcoding values:

```toml
[api]
# api_key is required for API access. Set via UMBRA_API__API_KEY environment variable.
# api_key = "change-me-before-deploying"

[transport.messenger]
# Account password. Prefer: UMBRA_TRANSPORT__MESSENGER__PASSWORD=<value>
password = ""

[transport.instagram]
# Account password. Prefer: UMBRA_TRANSPORT__INSTAGRAM__PASSWORD=<value>
password = ""

[transport.twitter]
# Twitter/X username. Prefer: UMBRA_TRANSPORT__TWITTER__USERNAME
username = ""
# Account email. Prefer: UMBRA_TRANSPORT__TWITTER__EMAIL
email = ""
# Account password. Prefer: UMBRA_TRANSPORT__TWITTER__PASSWORD=<value>
password = ""
```

See `umbra.toml.example` in the repository root for the full template.

---

### What NOT to do

```toml
# ❌ NEVER commit real credentials in umbra.toml (or any tracked file)
[api]
api_key = "sk-prod-abc123"

[transport.twitter]
password = "hunter2"
```

```bash
# ❌ NEVER pass secrets as CLI arguments (they appear in shell history and ps output)
umbra start --api-key sk-prod-abc123
```

```bash
# ✅ DO use environment variables
export UMBRA_API__API_KEY="sk-prod-abc123"
umbra start
```
