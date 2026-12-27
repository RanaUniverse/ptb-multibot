"""
admin.py

How admin will access different bots setup

Owner-only commands to control the bots: list, start, stop, clone.

They only talk to BotManager, so they work in any project.
Add them to a bot with one line: register_admin(app).
"""

import html
import logging
from typing import cast

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import CommandHandler, ContextTypes, filters

from .manager import BotManager
from .types import BotApplication

#
logger = logging.getLogger(__name__)


ADMIN_HELP = (
    "<b>Admin commands</b>\n\n"
    "/start - Starting The Bot\n"
    "/bot_list - all bots, 🟢 running 🔴 stopped\n"
    "/bot_start &lt;name&gt; - start a saved bot\n"
    "/bot_stop &lt;name&gt; - stop a running bot until restart or /bot_start\n"
    "/bot_clone &lt;name&gt; &lt;token&gt; - add a new bot and save it\n"
    "/admin - this list"
)


def get_manager(context: ContextTypes.DEFAULT_TYPE) -> BotManager:
    return cast(
        BotManager,
        context.bot_data["manager"],
    )


async def admin_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message:
        await message.reply_text(
            ADMIN_HELP,
            parse_mode=ParseMode.HTML,
        )


async def listbots(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message:
        return
    lines = get_manager(context).status_lines()
    await message.reply_text(
        "\n".join(lines) or "No bots",
        parse_mode=ParseMode.HTML,
    )


async def startbot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message:
        return
    if not context.args:
        await message.reply_text(
            "Usage: /bot_start name",
            parse_mode=ParseMode.HTML,
        )
        return

    manager = get_manager(context)
    name = context.args[0].lower()
    token = manager.all_tokens().get(name)
    if not token:
        await message.reply_text(
            f"Unknown name: {html.escape(name)}",
            parse_mode=ParseMode.HTML,
        )
        return
    await message.reply_text(
        await manager.try_start(name, token),
        parse_mode=ParseMode.HTML,
    )


async def stopbot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message:
        return
    if not context.args:
        await message.reply_text(
            "Usage: /bot_stop name",
            parse_mode=ParseMode.HTML,
        )
        return

    manager = get_manager(context)
    name = context.args[0].lower()
    if name not in manager.running:
        await message.reply_text(
            f"Not running: {html.escape(name)}",
            parse_mode=ParseMode.HTML,
        )
        return

    # reply first: this handler may be running inside the bot being stopped
    await message.reply_text(
        f"Stopping {html.escape(name)} ...",
        parse_mode=ParseMode.HTML,
    )
    await manager.stop_bot(name, "stopped by owner command")


async def clone_bot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat:
        return
    args = context.args or []
    if len(args) != 2:
        await message.reply_text(
            html.escape("Usage: /bot_clone <name> <token>"),
            parse_mode=ParseMode.HTML,
        )
        return

    name, token = args[0].lower(), args[1]
    manager = get_manager(context)

    note = ""
    if manager.cfg.delete_token_message:
        try:
            await message.delete()
        except TelegramError:
            logger.warning("Could not delete the /bot_clone message")
            note = (
                "\n⚠️ I could not delete your message. Please delete it yourself. "
                "If this was a group, revoke the token in @BotFather."
            )
    else:
        note = "\n🔐 Auto-delete is off. Please delete your message that has the token."

    result = await manager.clone(name, token)
    await context.bot.send_message(
        chat_id=chat.id,
        text=result + note,
        parse_mode=ParseMode.HTML,
    )


def register_admin(app: BotApplication) -> None:
    """
    Add the owner-only admin commands to one bot.
    """
    manager = cast(BotManager, app.bot_data["manager"])
    owner = (
        filters.User(manager.cfg.owner_id)
        & filters.ChatType.PRIVATE
        & filters.UpdateType.MESSAGE
    )
    app.add_handler(CommandHandler("admin", admin_help, filters=owner))
    app.add_handler(CommandHandler("bot_list", listbots, filters=owner))
    app.add_handler(CommandHandler("bot_start", startbot, filters=owner))
    app.add_handler(CommandHandler("bot_stop", stopbot, filters=owner))
    app.add_handler(CommandHandler("bot_clone", clone_bot, filters=owner))
