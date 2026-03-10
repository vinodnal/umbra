# Security Policy

## Supported Versions

Only the latest release on the `main` branch receives security patches.

| Version | Supported |
|---------|-----------|
| latest (main) | ✅ |
| older releases | ❌ |

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Report vulnerabilities by emailing the maintainers or opening a
[GitHub private security advisory](../../security/advisories/new).

Include as much of the following as possible:

- Type of vulnerability (e.g. command injection, key exposure, SSRF)
- Affected component(s) / package(s)
- Steps to reproduce
- Potential impact
- Suggested fix if you have one

You will receive an acknowledgement within **48 hours** and a status update
within **7 days**.

## Security Considerations

Umbra is a censorship-circumvention tool. Several areas deserve particular care:

| Area | Risk |
|------|------|
| Noise IK key material (`keys/`) | Private keys must never be committed or logged |
| API key (`UMBRA_API_KEY`) | Must be changed from the default `changeme` in production |
| Grafana admin password (`GRAFANA_PASSWORD`) | Must be changed from the default `admin` in production |
| Transport credentials (social/WhatsApp) | Bridge config must be kept confidential |
| SOCKS5/HTTP proxy | Listens locally by default; do not expose to the internet |
