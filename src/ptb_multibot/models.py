"""
models.py

Main model will be here of this multibot
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


from . import types

#


@dataclass(frozen=True, slots=True)
class LocalApi:
    server_url: str
    local_mode: bool = True

    @property
    def base_url(self) -> str:
        return f"{self.server_url.rstrip('/')}/bot"

    @property
    def base_file_url(self) -> str:
        return f"{self.server_url.rstrip('/')}/file/bot"


@dataclass(frozen=True, slots=True)
class BotOptions:
    """
    What the core need to know about one bot.
    If notify_chat_id -> None: -> Send Startup & ShutDown to Admin Account
    """

    local_api: LocalApi | None = None
    notify_chat_id: int | None = None
    persistence: types.BotPersistence | None = None
    extra: Any = None
    # my project's own config; the core never reads it


def _no_options(name: types.BotName) -> BotOptions:
    return BotOptions()


@dataclass(frozen=True, slots=True)
class CoreSettings:
    """
    Everything BotManager needs, passed in from outside.
    """

    owner_id: int
    # below it will register all the handlers funcitons
    register: Callable[[types.BotApplication], None]
    owner_name: str = "owner"
    notify_enabled: bool = True
    delete_token_message: bool = True
    timezone: str = "UTC"
    persistence_dir: Path | None = None
    persistence_interval: float = 60
    parse_mode: str | None = "HTML"
    # change the builder (timeouts, concurrency, proxy...) before build()
    configure_builder: (
        Callable[[types.BotName, types.BotBuilder], types.BotBuilder] | None
    ) = None
    tokens_file: Path = Path("data/extra_tokens.json")
    env_tokens: Mapping[types.BotName, types.BotToken] = field(
        default_factory=dict[types.BotName, types.BotToken]
    )
    options_for: Callable[[types.BotName], BotOptions] = _no_options

    def __post_init__(self) -> None:
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {self.timezone!r}") from exc
