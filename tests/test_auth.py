import base64

import pytest

from chaoxing_ng.auth import AESCipher, ensure_login
from chaoxing_ng.config import Config
from chaoxing_ng.exceptions import SessionInvalid


def test_aes_cipher_is_deterministic_and_block_aligned():
    cipher = AESCipher()
    first = cipher.encrypt("13800138000")
    second = cipher.encrypt("13800138000")
    assert first == second
    assert len(base64.b64decode(first)) % 16 == 0
    assert first != cipher.encrypt("13800138001")


def test_ensure_login_accepts_valid_cookie():
    class Client:
        def validate_session(self):
            return True

    assert ensure_login(Client(), Config(use_cookies=True)) is True


def test_ensure_login_requires_credentials():
    class Client:
        def validate_session(self):
            return False

    with pytest.raises(SessionInvalid):
        ensure_login(Client(), Config(use_cookies=False))
