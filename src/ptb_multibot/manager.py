"""
manager.py

This will setup the main model connections

This will do all thien thiens construct the thigns

BotManager: starts, stops, lists and announces many Telegram bots
inside one Python process. It knows nothing about your project's settings
or handlers; everything arrives through CoreSettings.
"""

import asyncio
import html
import json
import logging
import os
import re
import traceback
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import BotCommand, BotCommandScopeChat, Update
from telegram.constants import ParseMode
from telegram.error import InvalidToken, NetworkError
from telegram.ext import (
    ApplicationBuilder,
    Defaults,
    PersistenceInput,
    PicklePersistence,
)

from .models import BotOptions, CoreSettings
from .types import BotApplication, BotName, BotPersistence, BotToken, TokenMap

#
logger = logging.getLogger(__name__)

NAME_RE = re.compile(r"[a-z0-9_]{1,64}")


class BotManager:
    def __init__(self, cfg: CoreSettings) -> None:
        self.cfg = cfg
        # Every bot that is running right now: name -> application
        self.running: dict[BotName, BotApplication] = {}
        # only one bot can be add or removed at a time so i used lock
        self._lock = asyncio.Lock()
        self._tasks: set[asyncio.Task[None]] = set()

    # tokens related
    @staticmethod
    def is_valid_name(name: str) -> bool:
        return NAME_RE.fullmatch(name) is not None

    def _load_saved(self) -> TokenMap:
        """
        From the json file read the tokesn and use
        name -> token
        """
        try:
            return json.loads(self.cfg.tokens_file.read_text())
        except FileNotFoundError:
            return {}

    def all_tokens(self) -> TokenMap:
        """
        saved json + env tokens and env wins
        """
        return {**self._load_saved(), **self.cfg.env_tokens}

    def save_token(self, name: BotName, token: BotToken) -> None:
        path = self.cfg.tokens_file
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.touch(mode=0o600)
        tmp.chmod(0o600)
        tmp.write_text(json.dumps({**self._load_saved(), name: token}))
        tmp.replace(path)

    # build one bot
    def _persistence_for(
        self,
        name: BotName,
        opts: BotOptions,
    ) -> BotPersistence | None:
        if opts.persistence:
            return opts.persistence
        folder = self.cfg.persistence_dir
        if folder is None:
            return None
        folder.mkdir(parents=True, exist_ok=True)
        return PicklePersistence(
            filepath=folder / f"{name}.pickle",
            store_data=PersistenceInput(bot_data=False),
            update_interval=self.cfg.persistence_interval,
        )

    def _build(self, name: BotName, token: BotToken) -> BotApplication:
        """
        This will make the applicaion object which can start, stop and do things with bot
        """
        opts = self.cfg.options_for(name)

        builder = (
            ApplicationBuilder()
            .defaults(Defaults(parse_mode=self.cfg.parse_mode))
            .token(token)
        )

        persistence = self._persistence_for(name, opts)
        if persistence:
            if persistence.store_data.bot_data:
                raise ValueError("Set bot_data=False in persistence")
            builder = builder.persistence(persistence)

        if opts.local_api:
            builder = (
                builder.base_url(opts.local_api.base_url)
                .base_file_url(opts.local_api.base_file_url)
                .local_mode(opts.local_api.local_mode)
            )

        if self.cfg.configure_builder:
            builder = self.cfg.configure_builder(name, builder)

        app = builder.build()
        app.bot_data.update(name=name, options=opts, manager=self)
        app.bot_data["cfg"] = opts.extra
        self.cfg.register(app)
        return app

    # start the bot

    async def add_bot(self, name: BotName, token: BotToken) -> BotApplication:
        """
        Start one bot. Raises on failure, leaving nothing running.
        """
        async with self._lock:
            if name in self.running:
                raise ValueError("Already Running")
            app = self._build(name, token)

            try:
                await app.initialize()
                if any(
                    a.bot.username == app.bot.username for a in self.running.values()
                ):
                    raise ValueError("This bot runs unders another name")
                assert app.updater is not None
                await app.updater.start_polling(allowed_updates=Update.ALL_TYPES)
                await app.start()

            except BaseException:
                await self._quiet_cleanup(app)
                raise

            self.running[name] = app

            return app

    async def try_start(self, name: BotName, token: BotToken) -> str:
        """
        Start a bot and return a message that is safe to show.
        """
        try:
            app = await self.add_bot(name, token)
        except Exception as exc:
            # full details in the terminal, token hidden
            logger.error(
                "%s failed to start:\n%s",
                name,
                traceback.format_exc().replace(token, "<token>"),
            )
            if isinstance(exc, InvalidToken):
                return "❌ Invalid token"
            if isinstance(exc, NetworkError):
                return "❌ Network error, try again"
            if isinstance(exc, ValueError):
                return f"⚠️ {html.escape(str(exc))}"
            return f"❌ Failed: {type(exc).__name__}"

        logger.info("%s is live as @%s", name, app.bot.username)
        await self._set_admin_menu(app)
        await self._notify_startup(name, app)
        return f"✅ {name} is live as @{app.bot.username}"

    async def start_all(self) -> None:
        for name, token in self.all_tokens().items():
            result = await self.try_start(name, token)
            if name not in self.running:
                logger.error("%s: %s", name, result)
        if not self.running:
            logger.error("No bot could be started")

    # stop the bot

    async def _stop_app(self, app: BotApplication, reason: str) -> None:
        username = app.bot.username
        try:
            if app.updater and app.updater.running:
                await app.updater.stop()
                logger.info("@%s: polling stopped", username)
            if app.running:
                await app.stop()
            await self.notify(
                app,
                f"🛑 <b>@{username} stopping</b>\n<b>Reason:</b> {html.escape(reason)}",
            )
            await app.shutdown()
            logger.info("@%s: shutdown complete", username)
        except Exception:
            logger.exception("@%s: error while stopping", username)

    async def stop_bot(self, name: BotName, reason: str) -> bool:
        """
        Take the bot out of `running` (under the lock), then shut it down
        in the background: a bot cannot await its own shutdown inside its
        own handler. Returns False if it was not running.
        """
        async with self._lock:
            app = self.running.pop(name, None)
        if app is None:
            return False
        task = asyncio.create_task(self._stop_app(app, reason))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return True

    async def stop_all(self, reason: str) -> None:
        for name in list(self.running):
            await self.stop_bot(name, reason)
        await asyncio.gather(*self._tasks)

    @staticmethod
    async def _quiet_cleanup(app: BotApplication) -> None:
        """Best-effort cleanup of a bot that failed to start."""
        try:
            if app.updater and app.updater.running:
                await app.updater.stop()
            if app.running:
                await app.stop()
            await app.shutdown()
        except Exception:
            logger.warning("Quiet cleanup did not finish properly")

    # ------------------------------------------------------------------
    # notifications and menu
    # ------------------------------------------------------------------

    async def notify(self, app: BotApplication, text: str) -> None:
        """
        A failed notification must never crash anything.
        """
        if not self.cfg.notify_enabled:
            return
        chat_id = app.bot_data["options"].notify_chat_id or self.cfg.owner_id
        try:
            await app.bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=ParseMode.HTML,
            )
        except NetworkError as exc:  # TimedOut is a subclass of NetworkError
            logger.warning(
                "Notification failed for @%s: %s", app.bot.username, type(exc).__name__
            )
        except Exception:
            logger.exception("Notification failed for @%s", app.bot.username)

    async def _notify_startup(self, name: BotName, app: BotApplication) -> None:
        local_api = app.bot_data["options"].local_api
        server = local_api.server_url if local_api else "https://api.telegram.org"
        now = datetime.now(ZoneInfo(self.cfg.timezone))
        await self.notify(
            app,
            f"🚀 <b>@{app.bot.username} started</b> ({name})\n\n"
            f"<b>Owner:</b> {html.escape(self.cfg.owner_name)}\n"
            f"<b>Startup time:</b> {now:%Y-%m-%d %H:%M:%S} {now.tzname()}\n"
            f"<b>API server:</b> {html.escape(server)}\n"
            f"<b>PID:</b> <code>{os.getpid()}</code>",
        )

    async def _set_admin_menu(self, app: BotApplication) -> None:
        """Show the admin commands in the "/" menu, only in the owner's chat."""
        try:
            await app.bot.set_my_commands(
                [
                    BotCommand("admin", "Admin command list"),
                    BotCommand("bot_clone", "Add a bot: name token"),
                    BotCommand("bot_list", "Show all bots"),
                    BotCommand("bot_start", "Start a bot: name"),
                    BotCommand("bot_stop", "Stop a bot: name"),
                ],
                scope=BotCommandScopeChat(self.cfg.owner_id),
            )
        except Exception:
            logger.warning("Could not set admin menu for @%s", app.bot.username)

    async def clone(self, name: BotName, token: BotToken) -> str:
        """
        Validate, start and save a new bot. Returns a safe message.
        """

        known = self.all_tokens()
        if not self.is_valid_name(name):
            return "Name: only a-z, 0-9 and _, up to 64 characters"
        if name in known:
            return f"The name {html.escape(name)} is already used"
        if token in known.values():
            return "This token is already saved under another name"

        result = await self.try_start(name, token)
        app = self.running.get(name)
        if app and app.bot.token == token:
            # save only the token that is really running
            self.save_token(name, token)
        return result

    def status_lines(self) -> list[str]:
        return [
            (
                f"🟢 {name} @{self.running[name].bot.username}"
                if name in self.running
                else f"🔴 {name}"
            )
            for name in self.all_tokens()
        ]
