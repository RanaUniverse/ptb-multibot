<!-- app/multibot/README.md -->


# ptb_multibot -> One Python Many Bot

Run many Telegram bots from **one Python process**, and add more bots
from chat with owner-only admin commands.

Requires Python 3.11+ and `python-telegram-bot`. Nothing else.


## Important Notes:
`data/extra_tokens.json` -> Make sure to add this in gitignore as here it will try to keep the tokens in json format.


## Plug it into a project ()
1. If this is installing as Library:
```
pip install ptb-multibot
# or
uv add ptb-multibot
```

<!-- 1. Copy this `multibot/` folder into your project (for example `app/multibot/`). -->

2. Write one glue function that builds `CoreSettings`.
3. Start the manager from `main.py`.

### Glue (`setup.py`)

```python
from pathlib import Path

from app.multibot import BotManager, CoreSettings, register_admin


def register_all(app) -> None:
    # add your own handlers here, then the admin commands
    # app.add_handler(...)
    register_admin(app)


def build_manager() -> BotManager:
    return BotManager(
        CoreSettings(
            owner_id=123456789,                       # required
            register=register_all,                    # required
            owner_name="Rana Universe",
            delete_token_message=False,
            timezone="Asia/Kolkata",
            tokens_file=Path("data/extra_tokens.json"),
            env_tokens={"main": "123:ABC..."},        # name -> token
        )
    )
```

### Entry point (`main.py`)

```python
import asyncio
import signal

from app.setup import build_manager


async def run_all() -> None:
    manager = build_manager()

    stop = asyncio.Event()
    stop_reason = "normal exit"

    def request_stop(sig: signal.Signals) -> None:
        nonlocal stop_reason
        stop_reason = f"received {sig.name}"
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, request_stop, sig)

    try:
        await manager.start_all()
        if manager.running:
            await stop.wait()
        else:
            logger.error("No bot could be started")
    finally:
        await manager.stop_all(stop_reason)

asyncio.run(run_all())
```


### Only main.py setup
"Below is just a demo you need to careful about the private tokens."\
```python

import asyncio
import logging
from pathlib import Path
import signal


from telegram.ext import CommandHandler, MessageHandler, filters


from ptb_multibot import BotApplication, BotManager, CoreSettings, register_admin

#

logger = logging.getLogger(__name__)

def register_all(app: BotApplication) -> None:
    # add your own handlers here, then the admin commands
    # app.add_handler(...)

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, echo))

    register_admin(app)


def build_manager() -> BotManager:
    return BotManager(
        CoreSettings(
            owner_id=1234567890,  # required
            register=register_all,  # required
            owner_name="Rana Universe",
            delete_token_message=False,
            timezone="Asia/Kolkata",
            tokens_file=Path("data/extra_tokens.json"),
            env_tokens={
                "normal_name": "PrivateToken"
            },  # name -> token
        )
    )


async def run_all() -> None:
    # i need to pass the bot tokens in this manager
    manager = build_manager()

    stop = asyncio.Event()
    stop_reason = "normal exit"

    def request_stop(sig: signal.Signals) -> None:
        nonlocal stop_reason
        stop_reason = f"received {sig.name}"
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, request_stop, sig)

    try:
        await manager.start_all()
        if manager.running:
            await stop.wait()
        else:
            logger.error("No bot could be started")
    finally:
        await manager.stop_all(stop_reason)


def main() -> None:
    asyncio.run(run_all())


if __name__ == "__main__":
    main()
```





## Admin commands (owner only)

| Command | What it does |
| --- | --- |
| `/admin` | show this list |
| `/bot_list` | all bots, 🟢 running 🔴 stopped |
| `/bot_start <name>` | start a saved bot |
| `/bot_stop <name>` | stop a running bot |
| `/bot_clone <name> <token>` | add a new bot, start it, save its token |

`/bot_clone` deletes your message so the token does not stay in the chat.
The token is saved only if the bot really starts.

## Rules of the folder

- Never import anything from your project here. Everything comes in
  through `CoreSettings`.
- Use relative imports inside this folder.
- Project-specific things (config files, handlers, logging) stay outside.

## How "clone" works

One token is one bot identity, and Telegram allows only one poller per
token. So "cloning" means: **a new token from BotFather running the same
handlers**. The manager refuses a token that is already running under
another name.

Different behaviour per bot: pass `options_for=` to `CoreSettings`. It
receives the bot name and returns `BotOptions(extra=...)`. Your handlers
read it with `context.bot_data["cfg"]`.

## CoreSettings fields

| Field | Default | Meaning |
| --- | --- | --- |
| `owner_id` | required | Telegram user id allowed to use admin commands |
| `register` | required | function that adds handlers to each new bot |
| `owner_name` | `"owner"` | shown in startup notifications |
| `notify_enabled` | `True` | send start/stop messages to the owner |
| `timezone` | `"UTC"` | timezone for startup time |
| `tokens_file` | `data/extra_tokens.json` | where cloned tokens are saved |
| `env_tokens` | `{}` | tokens from env/config; they win over the file |
| `options_for` | no options | per-bot `BotOptions` |