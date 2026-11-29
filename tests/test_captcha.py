import httpx

from chaoxing_ng.captcha import CxCaptcha


class FakeOcr:
    def __init__(self):
        self.calls = 0

    def classification(self, image: bytes) -> str:
        self.calls += 1
        assert image == b"png-bytes"
        return "1234"


def test_captcha_try_pass_submits_recognized_code():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("processVerifyPng.ac"):
            return httpx.Response(200, content=b"png-bytes", headers={"Content-Type": "image/png"})
        return httpx.Response(302, headers={"Location": "https://mooc1.chaoxing.com/"})

    http = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    ocr = FakeOcr()
    solver = CxCaptcha("_uid=u1; fid=f1", ocr=ocr, http_client=http)

    assert solver.try_pass() is True
    assert ocr.calls == 1
    assert requests[-1].url.params["ucode"] == "1234"


def test_captcha_without_ocr_returns_false():
    http = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    solver = CxCaptcha("_uid=u1", ocr=None, http_client=http)
    assert solver.try_pass() is False
