from __future__ import annotations

import logging

import httpx

from .config import Config

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled

    def send(self, message: str) -> bool:
        if not self.enabled:
            return False
        try:
            return self._send(message)
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("通知发送失败: %s", exc)
            return False

    def _send(self, message: str) -> bool:
        return True


class DefaultNotification(NotificationService):
    def __init__(self) -> None:
        super().__init__(False)


class ServerChan(NotificationService):
    def __init__(self, url: str):
        super().__init__(bool(url))
        self.url = url

    def _send(self, message: str) -> bool:
        response = httpx.post(
            self.url,
            json={"text": message, "desp": message},
            headers={"Content-Type": "application/json;charset=utf-8"},
            timeout=15,
        )
        return response.status_code == 200


class Qmsg(NotificationService):
    def __init__(self, url: str):
        super().__init__(bool(url))
        self.url = url

    def _send(self, message: str) -> bool:
        response = httpx.post(self.url, params={"msg": message}, timeout=15)
        return response.status_code == 200


class Bark(NotificationService):
    def __init__(self, url: str):
        super().__init__(bool(url))
        self.url = url

    def _send(self, message: str) -> bool:
        response = httpx.post(self.url, params={"body": message}, timeout=15)
        return response.status_code == 200


class Telegram(NotificationService):
    def __init__(self, url: str, chat_id: str):
        super().__init__(bool(url and chat_id))
        self.url = url
        self.chat_id = chat_id

    def _send(self, message: str) -> bool:
        response = httpx.post(
            self.url,
            data={"chat_id": self.chat_id, "text": message, "parse_mode": "HTML"},
            timeout=15,
        )
        payload = response.json()
        return bool(payload.get("ok"))


NOTIFICATION_REGISTRY = {
    "DefaultNotification": DefaultNotification,
    "ServerChan": ServerChan,
    "Qmsg": Qmsg,
    "Bark": Bark,
    "Telegram": Telegram,
}


def build_notification(config: Config) -> NotificationService:
    name = config.notification_provider
    if name not in NOTIFICATION_REGISTRY:
        if name:
            logger.warning("未知通知 provider: %s", name)
        return DefaultNotification()
    if name == "Telegram":
        return Telegram(config.notification_url, config.tg_chat_id)
    return NOTIFICATION_REGISTRY[name](config.notification_url)
