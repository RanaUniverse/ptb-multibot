# ptb-multibot 🤖 One Python, Many Bots

Run many Telegram bots inside **one Python process**, and add more bots from chat with owner-only admin commands.

- **Python 3.12+**
- [`python-telegram-bot`](https://pypi.org/project/python-telegram-bot/) 22.x
- Linux or macOS for the example below (it uses `loop.add_signal_handler`, which Windows does not support)

## 📦 Install

```bash
pip install ptb-multibot
# or
uv add ptb-multibot
```

## 🚀 Quick start

Create a bot with [@BotFather](https://t.me/BotFather), and find your numeric Telegram user ID. Put both in environment variables so they never enter your code or Git history:

```bash
export OWNER_ID="your_numeric_id"
export BOT_TOKEN="your_token_from_BotFather"
```

`main.py`:

```python

import asyncio
import logging
import os
import signal
from pathlib import Path


from telegram import Update
from telegram.ext import CommandHandler, ContextTypes, MessageHandler, filters


from ptb_multibot import BotApplication, BotManager, CoreSettings, register_admin

#

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
# httpx logs request URLs at INFO, and Telegram URLs contain the bot token

logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message:
        await update.effective_message.reply_text("Hello 👋")


async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message and message.text:
        # parse_mode=None: user text must not be read as HTML
        await message.reply_text(message.text, parse_mode=None)


def register_all(app: BotApplication) -> None:
    """
    Called once for every bot, including cloned ones.
    """
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, echo))

    register_admin(app)


def build_manager() -> BotManager:
    return BotManager(
        CoreSettings(
            owner_id=int(os.environ["OWNER_ID"]),
            register=register_all,
            owner_name="Rana Universe",
            timezone="Asia/Kolkata",
            parse_mode="HTML",
            tokens_file=Path("data/extra_tokens.json"),
            env_tokens={"main": os.environ["BOT_TOKEN"]},  # name -> token
        )
    )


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


def main() -> None:
    asyncio.run(run_all())

if __name__ == "__main__":
    main()

```

## 🛠️ Admin commands (owner only, private chat)

| Command | What it does |
| --- | --- |
| `/admin` | Show the command list |
| `/bot_list` | All bots: 🟢 running, 🔴 stopped |
| `/bot_start <name>` | Start a saved bot |
| `/bot_stop <name>` | Stop a bot until restart or `/bot_start` |
| `/bot_clone <name> <token>` | Add a new bot, start it, save its token |

Names may use `a-z`, `0-9` and `_` (up to 32 characters). Use the same rule for the names in `env_tokens`.

If you stop every bot, you can no longer send commands. Restart the process to recover.

## 🔐 Security

- `/bot_clone` tries to delete your message by default (`delete_token_message=True`). If it cannot, delete it yourself.
- Cloned tokens are saved as **plain text** in `data/extra_tokens.json`, with owner-only file permissions (`600`).
- Add this to `.gitignore`:

```
data/
.env
```

- If a token leaks, revoke it in @BotFather instantly.

## 🧬 How cloning works

One token is one bot identity, and Telegram allows only one poller per token. So "cloning" means **a new token running the same handlers**. A bot that is already running under another name is refused. A token is saved only after the bot starts.

## ⚙️ CoreSettings

| Field | Default | Meaning |
| --- | --- | --- |
| `owner_id` | required | Telegram user ID allowed to use admin commands |
| `register` | required | Function that adds handlers to each bot |
| `owner_name` | `"owner"` | Shown in the startup message |
| `notify_enabled` | `True` | Send start/stop messages |
| `delete_token_message` | `True` | Delete the `/bot_clone` message |
| `timezone` | `"UTC"` | Timezone for the startup time |
| `tokens_file` | `Path("data/extra_tokens.json")` | Where cloned tokens are saved |
| `env_tokens` | `{}` | Tokens from env/config; these win over the file |
| `options_for` | no options | Function: bot name → `BotOptions` |

All messages use HTML parse mode by default, so escape user text with `html.escape()` (or pass `parse_mode=None`).

## 🎛️ Per-bot options

```python
from ptb_multibot import BotOptions, LocalApi


def options_for(name: str) -> BotOptions:
    if name == "main":
        return BotOptions(
            local_api=LocalApi(server_url="http://127.0.0.1:8081"),
            notify_chat_id=None,  
            # None means the owner's chat, This id indicates where startup,
            # shutdown noticaiton will send from the bot
            extra={"greeting": "Hi"},
        )
    return BotOptions()
```

Pass `options_for=options_for` to `CoreSettings`. Handlers read `extra` through `context.bot_data["cfg"]`. `LocalApi` is only needed if you run your own [Bot API server](https://github.com/tdlib/telegram-bot-api).

## 🔗 Links

- Source and issues: https://github.com/RanaUniverse/ptb-multibot


## Persistence

By default nothing is saved: `user_data`, `chat_data` and conversation
steps are lost on restart. To keep them, set a folder:

```python
from pathlib import Path

CoreSettings(
    owner_id=123456789,
    register=register_all,
    persistence_dir=Path("data/persistence"),
    persistence_interval=60,  # seconds between saves
)
```

Each bot gets its own file, `<name>.pickle`. Data is saved on this
interval and on a clean stop. A crash can lose the latest changes.

A `ConversationHandler` with `persistent=True` needs persistence, and a
`name`. Create the handler inside `register_all`, so bots don't share it.

`bot_data` is **not** persisted, because the library uses it internally.

Pickle files hold user data: keep them out of git, and only load files
you trust.

### Custom storage for one bot

`options_for` overrides `persistence_dir`:

```python
from telegram.ext import PersistenceInput, PicklePersistence
from ptb_multibot import BotOptions

def options_for(name: str) -> BotOptions:
    if name == "shop":
        return BotOptions(
            persistence=PicklePersistence(
                filepath="shop.pickle",
                store_data=PersistenceInput(bot_data=False),
            )
        )
    return BotOptions()
```

Pass `options_for=options_for` to `CoreSettings`.





## ⏱️ Timeouts


```python
from telegram.request import HTTPXRequest
from ptb_multibot import BotBuilder, CoreSettings


def configure_builder(name: str, builder: BotBuilder) -> BotBuilder:
    request = HTTPXRequest(
        connect_timeout=30,
        read_timeout=30,
        write_timeout=30,
        pool_timeout=30,
        media_write_timeout=300,
    )
    return builder.request(request)


CoreSettings(
    owner_id=123456789,
    register=register_all,
    configure_builder=configure_builder,  # no brackets
)
```

All values are in seconds. Each is a maximum wait, not a delay.

| Setting | Waiting for |
| --- | --- |
| `connect_timeout` | a connection to Telegram to open |
| `write_timeout` | data to be sent |
| `read_timeout` | Telegram's reply |
| `pool_timeout` | a free connection |
| `media_write_timeout` | file data to be sent (uploads) |

The function runs for every bot, including cloned ones.
These settings do not apply to `getUpdates`.

To change a timeout for one call only:

```python
await message.reply_document(file, read_timeout=120)
```

To handle a timeout:

```python
from telegram.error import TimedOut

try:
    await message.reply_text("Hi")
except TimedOut:
    # the message may still have been delivered
    logger.warning("Telegram did not answer in time")
```








## Parse mode

Your bots' messages use HTML by default. Set `parse_mode=None` for plain
text. The library's own admin messages always use HTML.

