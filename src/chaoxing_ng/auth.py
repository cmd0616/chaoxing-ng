from __future__ import annotations

import base64
import logging

import httpx
import pyaes

from .client import cookies_to_dict
from .config import Config
from .exceptions import SessionInvalid

logger = logging.getLogger(__name__)

AES_KEY = b"u2oh6Vu^HWe4_AES"
LOGIN_URL = "https://passport2.chaoxing.com/fanyalogin"


class AESCipher:
    """The legacy Chaoxing password cipher: CBC, PKCS7, key == IV."""

    @staticmethod
    def _pad(data: bytes) -> bytes:
        padding = 16 - len(data) % 16
        return data + bytes([padding]) * padding

    def encrypt(self, plaintext: str) -> str:
        aes = pyaes.AESModeOfOperationCBC(AES_KEY, AES_KEY)
        data = self._pad(plaintext.encode("utf-8"))
        encrypted = b"".join(aes.encrypt(data[i : i + 16]) for i in range(0, len(data), 16))
        return base64.b64encode(encrypted).decode("utf-8")


def login_with_password(client: object, config: Config, username: str, password: str) -> bool:
    cipher = AESCipher()
    session = httpx.Client(timeout=config.request_timeout, follow_redirects=True)
    try:
        response = session.post(
            LOGIN_URL,
            data={
                "fid": "-1",
                "uname": cipher.encrypt(username),
                "password": cipher.encrypt(password),
                "refer": "https%3A%2F%2Fi.chaoxing.com",
                "t": True,
                "forbidotherlogin": 0,
                "validate": "",
                "doubleFactorLogin": 0,
                "independentId": 0,
            },
        )
        payload = response.json()
        cookies = cookies_to_dict(session.cookies)
    except (httpx.HTTPError, ValueError) as exc:
        raise SessionInvalid(f"登录请求失败: {exc}") from exc
    finally:
        session.close()

    if not payload.get("status"):
        raise SessionInvalid(f"登录失败: {payload.get('msg2', payload.get('msg', '未知原因'))}")

    client.set_cookies(cookies)  # type: ignore[attr-defined]
    client.save_cookies(config.cookie_file)  # type: ignore[attr-defined]
    logger.info("账号密码登录成功，cookie 已保存")
    return True


def ensure_login(client: object, config: Config) -> bool:
    if config.use_cookies and client.validate_session():  # type: ignore[attr-defined]
        return True
    username = config.username_effective
    password = config.password_effective
    if username and password:
        return login_with_password(client, config, username, password)
    raise SessionInvalid("cookie 无效且没有可用的账号密码")
