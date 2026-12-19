import json

from ptb_multibot import BotManager, CoreSettings


def make_manager(tmp_path, env_tokens=None) -> BotManager:
    return BotManager(
        CoreSettings(
            owner_id=1,
            register=lambda app: None,
            tokens_file=tmp_path / "tokens.json",
            env_tokens=env_tokens or {},
        )
    )


def test_valid_names(tmp_path):
    m = make_manager(tmp_path)
    assert m.is_valid_name("my_bot1")
    assert not m.is_valid_name("Bad Name")
    assert not m.is_valid_name("")
    assert not m.is_valid_name("a" * 33)


def test_env_token_wins_over_file(tmp_path):
    m = make_manager(tmp_path, env_tokens={"main": "ENV"})
    m.save_token("main", "FILE")
    m.save_token("other", "X")
    assert m.all_tokens() == {"main": "ENV", "other": "X"}


def test_save_token_keeps_old_and_is_private(tmp_path):
    m = make_manager(tmp_path)
    m.save_token("a", "1")
    m.save_token("b", "2")
    path = tmp_path / "tokens.json"
    assert json.loads(path.read_text()) == {"a": "1", "b": "2"}
    assert path.stat().st_mode & 0o777 == 0o600


async def test_clone_rejects_bad_input(tmp_path):
    m = make_manager(tmp_path, env_tokens={"main": "T1"})
    assert "only a-z" in await m.clone("Bad Name", "T2")
    assert "already used" in await m.clone("main", "T2")
    assert "already saved" in await m.clone("new", "T1")
