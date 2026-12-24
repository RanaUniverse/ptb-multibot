"""
ptb_multibot -> One Python Many Bot

Run many Telegram bots (python-telegram-bot) inside ONE Python process,
and control them from chat with owner-only admin commands.

Public API:
    BotManager      start / stop / list / clone bots
    CoreSettings    everything the manager needs, passed in from outside
    BotOptions      per-bot options (local API server, notify chat, extra)
    LocalApi        optional local Telegram Bot API server settings
    register_admin  add /admin, /bot_list, /bot_start, /bot_stop, /bot_clone
"""

from importlib.metadata import PackageNotFoundError, version

from .admin import register_admin
from .manager import BotManager
from .models import BotOptions, CoreSettings, LocalApi
from .types import BotApplication, BotName, BotToken, TokenMap, BotBuilder

try:
    __version__ = version("ptb-multibot")  # distribution name, with hyphens
except PackageNotFoundError:  # running from source, not installed
    __version__ = "0+unknown"

__all__ = [
    "BotApplication",
    "BotManager",
    "BotName",
    "BotOptions",
    "BotToken",
    "BotBuilder",
    "CoreSettings",
    "LocalApi",
    "TokenMap",
    "__version__",
    "register_admin",
]
