"""pydantic-settings source for UmbraConfig environment variable overrides.

Replaces the limited :func:`~umbra.common.config._apply_env_overrides` function
with full nested-key support via ``env_nested_delimiter``.

New env-var format (double-underscore ``__`` as delimiter at every level):

    ``UMBRA_<SECTION>__<KEY>=value``
    ``UMBRA_<SECTION>__<NESTED>__<KEY>=value``

Examples::

    UMBRA_GENERAL__MODE=server
    UMBRA_GENERAL__LOG__LEVEL=debug          # nested key — works correctly
    UMBRA_CLIENT__SOCKS_LISTEN=0.0.0.0:1080
    UMBRA_CLIENT__RECONNECT_MAX_BACKOFF=120
    UMBRA_API__API_KEY=my-secret-key
    UMBRA_SERVER__MAX_SESSIONS=500

.. note::

    Transport names that contain hyphens (e.g. ``raw-tcp``) cannot be addressed
    via environment variables because hyphens are not valid in variable names.
    Edit ``umbra.toml`` directly for those transports.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from .config import (
    ApiConfig,
    BaseTransportConfig,
    ClientConfig,
    GeneralConfig,
    MetricsConfig,
    ServerConfig,
)


class UmbraSettings(BaseSettings):
    """pydantic-settings wrapper that reads ``UMBRA_*`` env vars.

    Construct with raw TOML data as keyword arguments; environment variables are
    layered on top automatically because :py:meth:`settings_customise_sources`
    places *env_settings* before *init_settings*.

    Example usage::

        with open(path, "rb") as f:
            raw = tomllib.load(f)
        settings = UmbraSettings(**raw)
        config = UmbraConfig(
            general=settings.general,
            client=settings.client,
            server=settings.server,
            api=settings.api,
            metrics=settings.metrics,
            transport=settings.transport,
        )
    """

    model_config = SettingsConfigDict(
        env_prefix="UMBRA_",
        env_nested_delimiter="__",
        extra="allow",
    )

    general: GeneralConfig = Field(default_factory=GeneralConfig)
    client: ClientConfig = Field(default_factory=ClientConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)
    api: ApiConfig = Field(default_factory=ApiConfig)
    metrics: MetricsConfig = Field(default_factory=MetricsConfig)
    transport: dict[str, BaseTransportConfig] = Field(default_factory=dict)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Environment variables take priority over init kwargs (TOML data)."""
        return env_settings, init_settings
