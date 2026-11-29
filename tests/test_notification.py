from types import SimpleNamespace

from chaoxing_ng import notification
from chaoxing_ng.config import Config


def test_serverchan_sends_json_payload(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr(notification.httpx, "post", fake_post)
    service = notification.build_notification(
        Config(notification_provider="ServerChan", notification_url="https://example.com/send")
    )
    assert service.send("完成") is True
    assert captured["json"] == {"text": "完成", "desp": "完成"}


def test_bark_sends_message_as_query_param(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr(notification.httpx, "post", fake_post)
    service = notification.build_notification(
        Config(notification_provider="Bark", notification_url="https://example.com/key")
    )
    assert service.send("完成") is True
    assert captured["params"] == {"body": "完成"}


def test_telegram_checks_ok_flag(monkeypatch):
    def fake_post(url, **kwargs):
        return SimpleNamespace(status_code=200, json=lambda: {"ok": True})

    monkeypatch.setattr(notification.httpx, "post", fake_post)
    service = notification.build_notification(
        Config(
            notification_provider="Telegram",
            notification_url="https://api.telegram.org/bot/sendMessage",
            tg_chat_id="42",
        )
    )
    assert service.send("完成") is True
