from __future__ import annotations

import logging
import random
from collections.abc import Callable
from typing import Any

import httpx

from .config import Config
from .parser import parse_cookie_string

logger = logging.getLogger(__name__)

try:
    from ddddocr import DdddOcr

    HAS_DDDDOCR = True
except ImportError:
    DdddOcr = None  # type: ignore[assignment]
    HAS_DDDDOCR = False

HOST = "https://mooc1.chaoxing.com"
GET_URL = HOST + "/processVerifyPng.ac"
SUBMIT_URL = HOST + "/html/processVerify.ac"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
)


def ocr_init() -> Any | None:
    if not HAS_DDDDOCR or DdddOcr is None:
        logger.warning("未安装 ddddocr，自动验证码识别不可用；可用 pip install 'chaoxing-ng[captcha]' 安装")
        return None
    try:
        return DdddOcr(show_ad=False)
    except Exception as exc:
        logger.warning("ddddocr 初始化失败: %s", exc)
        return None


class CxCaptcha:
    def __init__(
        self,
        cookie_string: str,
        ocr: Any = None,
        http_client: httpx.Client | None = None,
        manual_input: Callable[[bytes], str] | None = None,
    ):
        self.ocr = ocr if ocr is not None else ocr_init()
        self.manual_input = manual_input
        self._owns_http = http_client is None
        self.http = http_client or httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"},
            cookies=parse_cookie_string(cookie_string),
            follow_redirects=False,
            verify=False,
            timeout=15,
        )

    def try_pass(self) -> bool:
        if self.ocr is None and self.manual_input is None:
            return False
        for _ in range(3):
            try:
                image = self.http.get(GET_URL, params={"t": random.randint(0, 2**31 - 1)})
                if image.status_code != 200 or "image" not in image.headers.get("Content-Type", ""):
                    continue
                token = ""
                if self.ocr is not None:
                    token = str(self.ocr.classification(image.content)).strip()
                if not token and self.manual_input is not None:
                    token = self.manual_input(image.content)
                if not token:
                    continue
                submitted = self.http.get(SUBMIT_URL, params={"ucode": token, "app": 0})
                if submitted.status_code in (302, 303):
                    return True
            except Exception as exc:
                logger.warning("验证码处理失败: %s", exc)
        return False

    def close(self) -> None:
        if self._owns_http:
            self.http.close()


def build_captcha_handler(
    config: Config,
    cookie_string: str,
    manual_input: Callable[[bytes], str] | None = None,
) -> Callable[[], bool] | None:
    if not config.captcha_enabled:
        return None
    solver = CxCaptcha(cookie_string, manual_input=manual_input)
    if solver.ocr is None and manual_input is None:
        solver.close()
        return None
    return solver.try_pass
