import pytest

from core.env import env_bool, env_int, env_list


def test_env_bool_parses_known_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLAG", "yes")
    assert env_bool("FLAG", default=False) is True
    monkeypatch.setenv("FLAG", "0")
    assert env_bool("FLAG", default=True) is False


def test_env_bool_rejects_garbage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLAG", "maybe")
    with pytest.raises(ValueError, match="FLAG"):
        env_bool("FLAG", default=False)


def test_env_int_and_list_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NUM", raising=False)
    assert env_int("NUM", default=7) == 7
    monkeypatch.setenv("HOSTS", "a.com, b.com,,")
    assert env_list("HOSTS", default=[]) == ["a.com", "b.com"]
