"""Start, stop and clone tests. A fake app is used, so nothing calls Telegram."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from telegram import Chat, Message, MessageEntity, Update, User

from ptb_multibot import BotManager, CoreSettings, register_admin

events: list[str] = []


class FakeApp:
    def __init__(self, token: str) -> None:
        self.token = token
        self.running = False
        self.bot_data = {
            "options": SimpleNamespace(local_api=None, notify_chat_id=None)
        }
        self.bot = SimpleNamespace(
            token=token,
            username=f"bot_{token}",
            send_message=self._nothing,
            set_my_commands=self._nothing,
        )
        self.updater = SimpleNamespace(
            running=False, start_polling=self._poll, stop=self._unpoll
        )
        self.post_init = None

    async def _nothing(self, *args, **kwargs):
        await asyncio.sleep(0)

    async def _poll(self, **kwargs):
        events.append(f"poll {self.token}")
        self.updater.running = True

    async def _unpoll(self):
        await asyncio.sleep(0.01)
        events.append(f"unpoll {self.token}")
        self.updater.running = False

    async def initialize(self):
        await asyncio.sleep(0)
        if self.token == "bad":
            raise RuntimeError("boom")

    async def start(self):
        self.running = True

    async def stop(self):
        self.running = False

    async def shutdown(self):
        await asyncio.sleep(0)


@pytest.fixture
def manager(tmp_path, monkeypatch):
    events.clear()
    m = BotManager(
        CoreSettings(
            owner_id=1, register=lambda app: None, tokens_file=tmp_path / "t.json"
        )
    )
    monkeypatch.setattr(m, "_build", lambda name, token: FakeApp(token))
    return m


async def test_clone_saves_working_token(manager):
    assert "is live" in await manager.clone("a", "1")
    assert manager.all_tokens() == {"a": "1"}


async def test_failed_start_saves_nothing(manager):
    assert "Failed" in await manager.clone("a", "bad")
    assert manager.all_tokens() == {}
    assert manager.running == {}


async def test_same_name_race_keeps_first_token(manager):
    await asyncio.gather(manager.clone("a", "1"), manager.clone("a", "2"))
    assert manager.all_tokens() == {"a": "1"}


async def test_stop_all_stops_everything(manager):
    await manager.clone("a", "1")
    await manager.clone("b", "2")
    await manager.stop_all("test")
    assert manager.running == {}
    assert {"unpoll 1", "unpoll 2"} <= set(events)


@pytest.mark.xfail(strict=True, reason="new bot starts before old one stops")
async def test_restart_waits_for_old_bot(manager):
    await manager.clone("a", "1")
    await manager.stop_bot("a", "test")
    await manager.try_start("a", "1")
    await manager.stop_all("test")
    assert events[:3] == ["poll 1", "unpoll 1", "poll 1"]


@pytest.mark.xfail(strict=True, reason="broken tokens file raises")
async def test_broken_tokens_file_does_not_crash(manager):
    manager.cfg.tokens_file.write_text("")
    assert manager.all_tokens() == {}


@pytest.mark.xfail(strict=True, reason="post_init is never called")
async def test_post_init_runs(manager, monkeypatch):
    called = []

    async def post_init(app):
        called.append(True)

    app = FakeApp("1")
    app.post_init = post_init
    monkeypatch.setattr(manager, "_build", lambda name, token: app)
    await manager.add_bot("a", "1")
    assert called


@pytest.mark.parametrize(
    ("field", "user_id", "expected"),
    [("message", 1, True), ("edited_message", 1, False), ("message", 2, False)],
)
def test_admin_filter(manager, field, user_id, expected):
    handlers = []
    app = SimpleNamespace(bot_data={"manager": manager}, add_handler=handlers.append)
    register_admin(app)
    message = Message(
        1,
        datetime.now(UTC),
        Chat(user_id, Chat.PRIVATE),
        from_user=User(user_id, "x", False),
        text="/admin",
        entities=[MessageEntity(MessageEntity.BOT_COMMAND, 0, 6)],
    )
    message.set_bot(SimpleNamespace(username="mybot"))
    update = Update(1, **{field: message})
    assert bool(handlers[0].check_update(update)) is expected
