# Changelog

All notable changes to Umbra are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.4.0] — 2026-03-11

### Added
- **cli**: Run pnpm install before starting web in dev up by @vinodnal ([`8c482b1`](https://github.com/vinodnal/umbra/commit/8c482b1c8717167f94d8526720a4306281f29f5f))
- **cli**: Detect port conflicts and auto-install JS deps in dev up ([`b16e17a`](https://github.com/vinodnal/umbra/commit/b16e17ab322998504f7562d397093ada933293e3))
- **cli**: Improve dev up/down/ps startup and shutdown ([`6c0a5a5`](https://github.com/vinodnal/umbra/commit/6c0a5a52968aaf5f06373f4e6432fccd009785c3))


### Changed
- **client**: Migrate transport_manager.py to anyio.Lock for async lock management by @vinodnal ([`7905049`](https://github.com/vinodnal/umbra/commit/7905049838d2559d6931ae09b2dc8aa316c4ba6b))
- **server**: Migrate queue management to anyio streams for improved portability by @vinodnal ([`6e922e2`](https://github.com/vinodnal/umbra/commit/6e922e258f085fc38bca1ee099221d64555d0cc1))


### Documentation
- **webrtc**: Update module note to clarify asyncio dependency and migration limitations by @vinodnal ([`0d0aad0`](https://github.com/vinodnal/umbra/commit/0d0aad009159bae5293865ffc60267bb66855f09))
- **security**: Add secret provisioning guidelines ([`3d0326d`](https://github.com/vinodnal/umbra/commit/3d0326d1403c589c88a22ef4a263dd5b6aec0354))


### Fixed
- **test**: Correct metrics smoke test port from 9100 to 8081 by @vinodnal ([`12aeb50`](https://github.com/vinodnal/umbra/commit/12aeb5009230126b8178debc756174d915f2c0a7))
- **config**: Remove committed api_key from example config and document env var usage by @vinodnal ([`47440e4`](https://github.com/vinodnal/umbra/commit/47440e4a2b5531dd4f52837ec7d23ecfdd4185c6))
- **errors**: Narrow broad excepts in core modules (registry, mux, framing, logging) by @vinodnal ([`d349211`](https://github.com/vinodnal/umbra/commit/d349211355b2981196e304a179758a0f0758ca88))
- **crypto**: Narrow broad except to InvalidTag in decrypt ([`562ff19`](https://github.com/vinodnal/umbra/commit/562ff198147fac9f33d0d4ba967690ef5d927bc4))
- **config**: Narrow broad excepts in config loading helpers ([`02ba889`](https://github.com/vinodnal/umbra/commit/02ba8898d9725ef7a9e64791150ad7a68fb69ef6))
- **transport-social**: Narrow broad excepts in social transports ([`e2f494f`](https://github.com/vinodnal/umbra/commit/e2f494fb3365ac92b6e6ea35ccb348be6ca2734e))
- **client**: Narrow broad excepts in SOCKS5, HTTP proxy, and daemon ([`449f636`](https://github.com/vinodnal/umbra/commit/449f636172411d72cd035275d83e256083fa312b))
- **server**: Narrow broad excepts in server daemon ([`3da864f`](https://github.com/vinodnal/umbra/commit/3da864f4513b4758a1f888f529d67cf7c0de820c))
- **api**: Narrow broad excepts in REST API endpoints ([`e2b5edf`](https://github.com/vinodnal/umbra/commit/e2b5edfbbdd8669fb2395f4b44e045add12df419))
- **cli**: Narrow broad excepts in CLI commands ([`55ed404`](https://github.com/vinodnal/umbra/commit/55ed404ed8e036a59975e63b1e3abd5828dfb737))
- **transport-dns**: Narrow broad excepts in DNS transport ([`6085c78`](https://github.com/vinodnal/umbra/commit/6085c78254589e0a400bbe035f64cc9d2133e7f2))
- **tests**: Correct test failures after audit changes ([`3ccf8b2`](https://github.com/vinodnal/umbra/commit/3ccf8b2d559cc86b804178632d7282aed2b474f8))
- **cli**: Resolve ruff lint errors in dev.py ([`616377d`](https://github.com/vinodnal/umbra/commit/616377d98e336632c2edec91f7c0bf974bac299a))
- **cli**: Add cast import and fix mypy/ruff errors in dev.py ([`908cbbd`](https://github.com/vinodnal/umbra/commit/908cbbd01bec7f835bce340e389377c47329d785))
- **cli**: Suppress uv sync output and swallow file-lock errors in dev up ([`42173de`](https://github.com/vinodnal/umbra/commit/42173de20df9d8526b299742362c6462be7a1847))
- **docker**: Update uv pin from 0.5.29 to 0.10.8 to match lockfile format ([`a558fbc`](https://github.com/vinodnal/umbra/commit/a558fbc4886718f4c9cd1023b3b951a54bbf0eb7))

## [0.3.6] — 2026-03-10

### Fixed
- **web**: Handle undefined value in Tooltip formatter for recharts 3.x compatibility by @vinodnal ([`019deeb`](https://github.com/vinodnal/umbra/commit/019deeb1b58f563b74e30818fc5aad7bee0567be))
- **web**: Use type-inferred Tooltip formatter for recharts 3.x compatibility by @vinodnal ([`9ae96d2`](https://github.com/vinodnal/umbra/commit/9ae96d2c3af894ca49c1c8f000452e227f7fd0e7))

## [0.3.5] — 2026-03-10

### Fixed
- **web**: Add ESLint config and public directory by @vinodnal ([`9e95d66`](https://github.com/vinodnal/umbra/commit/9e95d66f3984da6f7f2ccfd0503778e7be789dcb))

## [0.3.4] — 2026-03-10

### Fixed
- **web**: Resolve TypeScript type errors in web dashboard by @vinodnal ([`c317d09`](https://github.com/vinodnal/umbra/commit/c317d09232f6404209ed3d452d544d0d9d042000))

## [0.3.3] — 2026-03-10

### Fixed
- **ci**: Regenerate pnpm lockfile and switch to workspace-aware Docker build by @vinodnal ([`1976695`](https://github.com/vinodnal/umbra/commit/19766952cfb673bd1d4229fc555c75ae0a957180))

## [0.3.2] — 2026-03-10

### Fixed
- **ci**: Resolve pnpm version conflict breaking CI on main by @vinodnal ([`4a52e3d`](https://github.com/vinodnal/umbra/commit/4a52e3da606c93deb9ffe22cdc0e736af3177143))


### Security
- **ci**: One-click deploy, TLS overlay, quickstart, doc fixes, pin uv by @vinodnal ([`0b4c332`](https://github.com/vinodnal/umbra/commit/0b4c3321e251dfa9da8a7195cf2431ee2be6f9fe))

## [0.3.1] — 2026-03-10

### Fixed
- **ci**: Check cz bump exit code instead of grep to avoid pipefail race by @vinodnal ([`01899d8`](https://github.com/vinodnal/umbra/commit/01899d8341d157b012e915427148d2b97acfb088))
- **ci**: Check cz bump exit code instead of grep to avoid pipefail race by @vinodnal ([#8](https://github.com/vinodnal/umbra/pull/8))

## [0.3.0] — 2026-03-10

### Release
- V0.2.0 - merge dev into main by @vinodnal ([#6](https://github.com/vinodnal/umbra/pull/6))

## [0.2.0] — 2026-03-10

### Added
- Complete web dashboard, CLI, API, and Docker setup by @vinodnal ([`3183d87`](https://github.com/vinodnal/umbra/commit/3183d87945d4b04aee8c847001d531c1126912b4))
- Add keys page; fix gitignore for web app route by @vinodnal ([`32f46f5`](https://github.com/vinodnal/umbra/commit/32f46f59cc98431fdde57d2fd5afa6a3a84f8f2e))
- Implement DNS + WebRTC transports, monitoring, and docs by @vinodnal ([`66e5c59`](https://github.com/vinodnal/umbra/commit/66e5c59232012a3740aec04a8b43cce356267436))
- Implement core transport modules and expand test coverage by @vinodnal ([`6eef54e`](https://github.com/vinodnal/umbra/commit/6eef54e4b534d5be8a1e72e0c5c555cb180d3e0e))
- Raw transport tests, docs, health checks, CLI/API unit tests by @vinodnal ([`6d8f906`](https://github.com/vinodnal/umbra/commit/6d8f906fb51c41e9617d378130d5e6bd48b6674f))
- WebRTC tests, responsive layout, Docker verify, API reference docs by @vinodnal ([`22ddc58`](https://github.com/vinodnal/umbra/commit/22ddc5849c6d807fe8341629b763acf9eaa8de2c))
- Integration tests for DNS, SOCKS5, and WebRTC tunnels by @vinodnal ([`ffec6de`](https://github.com/vinodnal/umbra/commit/ffec6de8d18ee14485cfda222e655a70fc5c0b17))
- Dev workflow — configs, key setup, VS Code tasks, dev.ps1 by @vinodnal ([`23d238e`](https://github.com/vinodnal/umbra/commit/23d238e7463a920800dd207d7ee8c6a911c86102))
- **web**: Rebuild umbra-web dashboard with shadcn/ui + framer-motion by @vinodnal ([`694e9f1`](https://github.com/vinodnal/umbra/commit/694e9f160d9d2f19e04010be1271c41462f2f674))
- Embed API server in client and server daemons; update related configurations and documentation by @vinodnal ([`bfad289`](https://github.com/vinodnal/umbra/commit/bfad2894039a477a9c127c74bf3b22dca53edd1b))
- Add web dashboard task and update development scripts; enhance documentation with design diagram reference by @vinodnal ([`7296e28`](https://github.com/vinodnal/umbra/commit/7296e28a216ffedf94f155e0e1f0ffc14bb2f1e9))
- Enhance transport statistics tracking in client and server daemons; improve byte formatting in CLI output by @vinodnal ([`91f9dfc`](https://github.com/vinodnal/umbra/commit/91f9dfc49b70b54032610aba164d16de06be0e97))
- **transport**: Add Twitter/X DM transport by @vinodnal ([`31de741`](https://github.com/vinodnal/umbra/commit/31de741baaee9d529b9d8d1ca9c5653f87808d0a))
- **dev**: Enable Twitter/X transport in dev mode flow by @vinodnal ([`a29bf56`](https://github.com/vinodnal/umbra/commit/a29bf56b9007cad8392decdbe8595b233670adb6))
- **api/web**: Expand REST API and dashboard by @vinodnal ([`d512df9`](https://github.com/vinodnal/umbra/commit/d512df9600c0889c30977482bef3ea3e44171e27))
- **server,client**: Harden daemons with robust error handling and retry by @vinodnal ([`8b7ec93`](https://github.com/vinodnal/umbra/commit/8b7ec93e5a8a40413a9ca786ccbab20e5c7bc884))
- **cli**: Add dev subcommands for development environment management and include umbra-core dependency by @vinodnal ([`b16493c`](https://github.com/vinodnal/umbra/commit/b16493c836bc0789edbb073fbdfcb1df41246052))
- **dev**: Enhance umbra dev CLI with new commands and logging improvements by @vinodnal ([`7068242`](https://github.com/vinodnal/umbra/commit/70682428bc17ac9465e42b83363208fe22111112))
- Auto-install pre-commit hooks in dev setup + add docs by @vinodnal ([`139eaf6`](https://github.com/vinodnal/umbra/commit/139eaf6d0a65521a96143b6d6196962ca45a0fe3))
- **cli**: Combined log tailing, --follow on up, clear logs on start by @vinodnal ([`c6a03dd`](https://github.com/vinodnal/umbra/commit/c6a03dd1cfa672fc674bcc448bdce30c6df31a66))
- **daemon,cli**: Graceful shutdown on SIGTERM / CTRL_BREAK_EVENT by @vinodnal ([`248e103`](https://github.com/vinodnal/umbra/commit/248e1038b4e81d3f15c45f8d462e721a681c9580))
- Make transports pluggable and actionable via API/CLI/Web by @Copilot ([#3](https://github.com/vinodnal/umbra/pull/3))
- Transport schema endpoint, schema-driven config UI, and transports show CLI by @vinodnal ([`c1bad01`](https://github.com/vinodnal/umbra/commit/c1bad01185730f7865f89919d1da73cb3599f3af))
- **api,cli,web**: Daemon restart, config hot-reload, schema form UI, and WS push by @vinodnal ([`9caf8c1`](https://github.com/vinodnal/umbra/commit/9caf8c154e9b46736e4e0cdc6bb5ddbd7bfac76c))
- Transport control, daemon restart, config hot-reload, schema UI, WS push by @vinodnal ([#4](https://github.com/vinodnal/umbra/pull/4))
- **common,cli,api,web**: ConfigManager, env-var overrides, TOML comment preservation by @vinodnal ([#5](https://github.com/vinodnal/umbra/pull/5))
- **core,client,server**: Add granular structured logging across all modules by @vinodnal ([`b4b8e0f`](https://github.com/vinodnal/umbra/commit/b4b8e0f204fd878deb88b1cd156bc1e320e980fb))


### Changed
- Move dev_setup logic into umbra dev setup; delete scripts/dev_setup.py by @vinodnal ([`49ecc0e`](https://github.com/vinodnal/umbra/commit/49ecc0e80d3b5f5eed8ca0d50d16545966c1e249))


### Documentation
- Initial project design - architecture guide, progress tracker by @vinodnal ([`cdcd01c`](https://github.com/vinodnal/umbra/commit/cdcd01c91e73d157571af743221315a9ed849f56))
- Sync README and development.md with actual code by @vinodnal ([`487ef38`](https://github.com/vinodnal/umbra/commit/487ef38218b92ad869c3ac37e3b8e42aa0d25b8a))
- Update dev workflow docs; track .vscode/tasks.json; all 230 tests pass by @vinodnal ([`dac5d64`](https://github.com/vinodnal/umbra/commit/dac5d644e2bbb7b26f042a9511e0a8d097341932))
- Sync api-reference, development, and configuration with transport control changes by @vinodnal ([`1dfda60`](https://github.com/vinodnal/umbra/commit/1dfda60a40bb5e3801629d7e660a1af8e4379d88))
- Update agent instructions, development guide, README, and PROGRESS by @vinodnal ([`6643f58`](https://github.com/vinodnal/umbra/commit/6643f582548648ddf00809b194ff51c3967bd4d1))


### Fixed
- Install workspace packages, fix framing decoder and encoding tests by @vinodnal ([`fc2855d`](https://github.com/vinodnal/umbra/commit/fc2855d0153932426498f43a014f162d15cf5687))
- Correct transport entry points and structlog PrintLogger error by @vinodnal ([`0527701`](https://github.com/vinodnal/umbra/commit/0527701187484d88429232decd0b80d2872a78f8))
- Add module-level app instance to umbra.api.app for uvicorn by @vinodnal ([`18915fa`](https://github.com/vinodnal/umbra/commit/18915fa24dd44aca2c65669c52b415b07155546f))
- Ensure only enabled transports are used in client and server daemons by @vinodnal ([`5c4d6d5`](https://github.com/vinodnal/umbra/commit/5c4d6d5dcae6291226e5c34881c9bdbb96e337d3))
- Session stats, reconnect, and stream error isolation by @vinodnal ([`59b6d1e`](https://github.com/vinodnal/umbra/commit/59b6d1e93b99f030cf12a5b182753f18e4ccad10))
- Resolve all ruff lint errors for CI green by @vinodnal ([`56efc57`](https://github.com/vinodnal/umbra/commit/56efc5723cc1017241a29119d710192fd260e320))
- Resolve all 106 mypy --strict errors across 24 packages by @vinodnal ([`e749c7a`](https://github.com/vinodnal/umbra/commit/e749c7a4da0c58aa867d636dabe1ef84565c1397))
- Use getattr for Windows-only subprocess.CREATE_NEW_PROCESS_GROUP by @vinodnal ([`472a1a5`](https://github.com/vinodnal/umbra/commit/472a1a53f676d13152a8e35ce92d0444dcdb19cb))
- Resolve ruff TC003/TC006/RUF100/E501 lint errors by @vinodnal ([`9f115a1`](https://github.com/vinodnal/umbra/commit/9f115a146fbf742d3647471ae44c31ad6c1dac35))
- Apply ruff and mypy fixes across packages by @vinodnal ([`869428c`](https://github.com/vinodnal/umbra/commit/869428cec9bce1cf2137536cf01cc48fbe17e5a6))
- Skip non-Python packages (umbra-web) in build loop by @vinodnal ([`4baee2a`](https://github.com/vinodnal/umbra/commit/4baee2a40bc3453e0734e73706b1d64ca265fa05))
- Copy uv.lock into Docker builder stage so uv sync --frozen works by @vinodnal ([`f067f73`](https://github.com/vinodnal/umbra/commit/f067f73ba18f0abefb18ad90f9723b413ce3d52b))
- Create keys/state dirs as root before switching to umbra user by @vinodnal ([`248fee0`](https://github.com/vinodnal/umbra/commit/248fee00b92c303df37e7cd73bbc0ea4700ec0d1))
- Switch mypy hook to local uv run, remove no-commit-to-branch by @vinodnal ([`b515e0d`](https://github.com/vinodnal/umbra/commit/b515e0d2043824994fdd4540b8ebd5de60b6457b))
- Improve process termination handling and state management by @vinodnal ([`9fd4785`](https://github.com/vinodnal/umbra/commit/9fd47855da6344111eb68e6760f169e58c46ffd7))
- **cli**: Reliable process kill/liveness check on Windows by @vinodnal ([`c373bea`](https://github.com/vinodnal/umbra/commit/c373bea1b505e56ccbc6086dd7b54c4cf863900e))
- **cli**: Replace ctypes.windll with ctypes.WinDLL to satisfy mypy strict by @vinodnal ([`1bc8023`](https://github.com/vinodnal/umbra/commit/1bc8023397aff3a2dfca10f9c2eda8dae84df77e))
- **logging**: Reconfigure stdout/stderr to UTF-8 on Windows by @vinodnal ([`08904cc`](https://github.com/vinodnal/umbra/commit/08904cca273c2f3c6d973f809d94bfa85c893e31))
- **cli**: Install commit-msg pre-commit hook in dev setup by @vinodnal ([`a38fe70`](https://github.com/vinodnal/umbra/commit/a38fe7026816c86631621d6ca3f77a9326623b7c))
- **client,api,web**: Implement transport reconnect and add Restart Daemon to UI by @vinodnal ([`bd87458`](https://github.com/vinodnal/umbra/commit/bd87458934a20b3bdeb580e56e2b167dd304c56f))
- **client**: Type _active_transport as Any to resolve Pylance attr errors by @vinodnal ([`2d682db`](https://github.com/vinodnal/umbra/commit/2d682dbdb3226280dc81fb5f2dad0fe28d17643d))
- **api**: Shield uvicorn from anyio cancellation to eliminate CancelledError on restart by @vinodnal ([`cdba822`](https://github.com/vinodnal/umbra/commit/cdba822139e315990eacf6a0e0e406bb946b63d7))

[Unreleased]: https://github.com/vinodnal/umbra/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/vinodnal/umbra/compare/v0.3.6...v0.4.0
[0.3.6]: https://github.com/vinodnal/umbra/compare/v0.3.5...v0.3.6
[0.3.5]: https://github.com/vinodnal/umbra/compare/v0.3.4...v0.3.5
[0.3.4]: https://github.com/vinodnal/umbra/compare/v0.3.3...v0.3.4
[0.3.3]: https://github.com/vinodnal/umbra/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/vinodnal/umbra/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/vinodnal/umbra/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/vinodnal/umbra/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/vinodnal/umbra/releases/tag/v0.2.0

