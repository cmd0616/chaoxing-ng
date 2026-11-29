from __future__ import annotations

import json
import random
import re
import time
from typing import Any

import httpx
from openai import OpenAI

from ..config import Config
from ..models import Question
from .base import TikuProvider

AI_SYSTEM_PROMPTS = {
    "single": (
        "单选题。只选一个选项，输出选项完整内容而不是字母。"
        "只输出 JSON：{\"Answer\": [\"答案\"]}。"
    ),
    "multiple": (
        "多选题。至少选两个选项，输出选项完整内容而不是字母。"
        "只输出 JSON：{\"Answer\": [\"答案1\", \"答案2\"]}。"
    ),
    "completion": "填空题。只输出 JSON：{\"Answer\": [\"答案\"]}。",
    "judgement": "判断题。只能回答“正确”或“错误”。只输出 JSON：{\"Answer\": [\"正确\"]}。",
    "shortanswer": "简答题。给出简明完整答案。只输出 JSON：{\"Answer\": [\"答案\"]}。",
}


def parse_answer_content(content: str) -> str:
    cleaned = (content or "").strip()
    match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.DOTALL | re.IGNORECASE)
    if match:
        cleaned = match.group(1).strip()
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        return ""
    answers = payload.get("Answer") if isinstance(payload, dict) else None
    if isinstance(answers, list):
        return "\n".join(str(item).strip() for item in answers if str(item).strip()).strip()
    return str(answers).strip() if isinstance(answers, str) else ""


def _option_text(question: Question) -> str:
    return "\n".join(
        re.sub(r"^[A-Za-z][\.、:：\)）]?\s*", "", line)
        for line in question.options.splitlines()
        if line.strip()
    )


class TikuYanxi(TikuProvider):
    name = "TikuYanxi"
    API = "https://tk.enncy.cn/query"

    def __init__(self, config: Config, cache: Any = None):
        super().__init__(config, cache)
        self.tokens = list(config.tokens)
        self._token_index = 0
        if not self.tokens:
            self.disabled = True

    def _query(self, question: Question) -> str:
        for _ in range(len(self.tokens)):
            token = self.tokens[self._token_index % len(self.tokens)]
            try:
                response = httpx.get(
                    self.API,
                    params={"question": question.title, "token": token},
                    timeout=15,
                    verify=False,
                )
                payload = response.json()
            except (httpx.HTTPError, ValueError):
                self._token_index += 1
                continue
            if "次数不足" in response.text or payload.get("times") == 0:
                self._token_index += 1
                continue
            if payload.get("code") == 0:
                data = payload.get("data") or {}
                answer = data.get("answer") if isinstance(data, dict) else data
                if answer:
                    return str(answer).strip()
        return ""


class TikuGo(TikuProvider):
    name = "TikuGo"
    API = "https://q.icodef.com/wyn-nb?v=4"
    FLOW_CONTROL_WORDS = ("流控限制", "速度太快", "并发限制", "忙不过来")

    def __init__(self, config: Config, cache: Any = None):
        super().__init__(config, cache)
        self.authorization = config.go_authorization
        self.min_interval = config.go_min_interval
        self.retry_times = max(1, config.go_retry_times)
        self.backoff = config.go_retry_backoff

    def _query(self, question: Question) -> str:
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if self.authorization:
            headers["Authorization"] = self.authorization
        for attempt in range(self.retry_times):
            self.wait_interval(self.min_interval)
            try:
                response = httpx.post(
                    self.API,
                    data={"question": question.title},
                    headers=headers,
                    timeout=15,
                )
                payload = response.json()
            except (httpx.HTTPError, ValueError):
                time.sleep(min(self.backoff * (2**attempt), 30))
                continue
            message = str(payload.get("msg", ""))
            if any(word in message for word in self.FLOW_CONTROL_WORDS):
                time.sleep(min(self.backoff * (2**attempt), 30))
                continue
            answer = payload.get("data")
            if payload.get("code") in (0, 1, 200) and answer:
                return str(answer).strip()
        return ""


class TikuLike(TikuProvider):
    name = "TikuLike"
    QUERY_API = "https://app.datam.site/api/v1/query"

    def __init__(self, config: Config, cache: Any = None):
        super().__init__(config, cache)
        self.tokens = list(config.tokens)
        if not self.tokens:
            self.disabled = True

    def _build_query(self, question: Question) -> str:
        prefix = {
            "single": "【单选题】",
            "multiple": "【多选题】",
            "judgement": "【判断题】",
            "completion": "【填空题】",
            "shortanswer": "【简答题】",
        }.get(question.type, "")
        options = _option_text(question)
        return f"{prefix}{question.title}" + (f"\n{options}" if options else "")

    def _query(self, question: Question) -> str:
        for _ in range(max(1, self.config.likeapi_retry_times)):
            token = random.choice(self.tokens)
            try:
                response = httpx.post(
                    self.QUERY_API,
                    json={
                        "query": self._build_query(question),
                        "model": self.config.likeapi_model,
                        "search": self.config.likeapi_search,
                        "vision": self.config.likeapi_vision,
                    },
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=30,
                    verify=False,
                )
                payload = response.json()
            except (httpx.HTTPError, ValueError):
                continue
            answer = self._parse_payload(payload, question.type)
            if answer:
                return answer
            if not self.config.likeapi_retry:
                break
        return ""

    @staticmethod
    def _parse_payload(payload: dict[str, Any], question_type: str) -> str:
        results = payload.get("results") or payload
        output = results.get("output") if isinstance(results, dict) else None
        if isinstance(output, str):
            try:
                output = json.loads(output)
            except json.JSONDecodeError:
                return output.strip()
        if not isinstance(output, dict):
            return ""
        answer_type = output.get("questionType")
        if answer_type == "CHOICE":
            selected = output.get("selectedOptions") or []
            return "\n".join(str(item).strip() for item in selected if str(item).strip())
        if answer_type == "FILL_IN_BLANK":
            blanks = output.get("blanks") or []
            return "\n".join(str(item).strip() for item in blanks if str(item).strip())
        if answer_type == "JUDGMENT":
            return "正确" if output.get("isCorrect") else "错误"
        other = output.get("otherText")
        return str(other).strip() if other else ""


class TikuAdapter(TikuProvider):
    name = "TikuAdapter"

    def __init__(self, config: Config, cache: Any = None):
        super().__init__(config, cache)
        self.url = config.adapter_url
        if not self.url:
            self.disabled = True

    def _query(self, question: Question) -> str:
        type_map = {"single": 0, "multiple": 1, "completion": 2, "judgement": 3}
        options = [re.sub(r"^[A-Za-z]\.?、?\s?", "", line) for line in question.options.splitlines() if line.strip()]
        try:
            response = httpx.post(
                self.url,
                json={"question": question.title, "options": options, "type": type_map.get(question.type, 4)},
                timeout=30,
                verify=False,
            )
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return ""
        answers = (payload.get("answer") or {}).get("bestAnswer") or []
        return "\n".join(str(item).strip() for item in answers if str(item).strip())


class AIProvider(TikuProvider):
    name = "AI"

    def __init__(self, config: Config, cache: Any = None, client: Any = None):
        super().__init__(config, cache)
        self.endpoint = config.ai_endpoint
        self.model = config.ai_model
        self.api_key = config.ai_key
        self.timeout = config.ai_timeout
        self.max_retries = max(1, config.ai_max_retries)
        self.min_interval = config.ai_min_interval
        self.http_proxy = config.http_proxy
        self._client = client
        if not self.api_key:
            self.disabled = True

    @property
    def available(self) -> bool:
        return bool(self.api_key.strip())

    def _client_instance(self) -> Any:
        if self._client is None:
            kwargs: dict[str, Any] = {"base_url": self.endpoint, "api_key": self.api_key}
            if self.http_proxy:
                kwargs["http_client"] = httpx.Client(proxy=self.http_proxy)
            self._client = OpenAI(**kwargs)
        return self._client

    def _messages(self, question: Question) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = [
            {"role": "system", "content": AI_SYSTEM_PROMPTS.get(question.type, AI_SYSTEM_PROMPTS["shortanswer"])}
        ]
        feedback = self.work_feedback
        if feedback:
            text = feedback if isinstance(feedback, str) else "\n".join(str(item) for item in feedback)
            messages.append(
                {
                    "role": "system",
                    "content": f"上一次作答有误，请结合以下反馈纠正：\n{text}",
                }
            )
        user = f"题目：{question.title}"
        options = _option_text(question)
        if options:
            user += f"\n选项：\n{options}"
        messages.append({"role": "user", "content": user})
        return messages

    def _query(self, question: Question) -> str:
        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            self.wait_interval(self.min_interval)
            try:
                kwargs: dict[str, Any] = {
                    "model": self.model,
                    "messages": self._messages(question),
                    "timeout": self.timeout,
                }
                if "api.deepseek.com" in self.endpoint.lower() and self.model.lower().startswith("deepseek-v4"):
                    kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
                completion = self._client_instance().chat.completions.create(**kwargs)
                content = completion.choices[0].message.content or ""
                answer = parse_answer_content(str(content))
                if answer:
                    return answer
                last_error = ValueError("AI 返回内容无法解析")
            except Exception as exc:  # network, rate limit, malformed response
                last_error = exc
            if attempt + 1 < self.max_retries:
                time.sleep(min(2**attempt, 4))
        if last_error:
            raise RuntimeError(f"AI 答题失败: {last_error}")
        return ""

    def check(self) -> bool:
        if not self.available:
            return False
        try:
            placeholder = Question(id="check", title="1+1等于几？", options="", type="completion")
            return bool(self._query(placeholder))
        except Exception:
            return False

    def answer(self, question: Question) -> str:
        return self._query(question)


class SiliconFlow(TikuProvider):
    name = "SiliconFlow"

    def __init__(self, config: Config, cache: Any = None):
        super().__init__(config, cache)
        self.endpoint = config.siliconflow_endpoint
        self.api_key = config.siliconflow_key
        self.model = config.siliconflow_model
        self.min_interval = config.ai_min_interval
        if not self.api_key:
            self.disabled = True

    def _query(self, question: Question) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": AI_SYSTEM_PROMPTS.get(question.type, AI_SYSTEM_PROMPTS["shortanswer"])},
                {"role": "user", "content": f"题目：{question.title}\n选项：\n{_option_text(question)}"},
            ],
            "stream": False,
            "max_tokens": 4096,
            "temperature": 0.7,
            "top_p": 0.7,
            "response_format": {"type": "text"},
        }
        for attempt in range(max(1, self.config.ai_max_retries)):
            self.wait_interval(self.min_interval)
            try:
                response = httpx.post(
                    self.endpoint,
                    json=payload,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    timeout=max(30.0, self.config.ai_timeout),
                )
                parsed = response.json()
                content = parsed["choices"][0]["message"]["content"]
                answer = parse_answer_content(str(content))
                if answer:
                    return answer
            except (httpx.HTTPError, ValueError, KeyError, IndexError):
                pass
            if attempt + 1 < self.config.ai_max_retries:
                time.sleep(min(2**attempt, 4))
        return ""

    def check(self) -> bool:
        if not self.api_key:
            return False
        return bool(
            self._query(Question(id="check", title="1+1等于几？", options="", type="completion"))
        )


class TikuManual(TikuProvider):
    name = "TikuManual"

    def __init__(self, config: Config, cache: Any = None):
        super().__init__(config, cache)
        self.is_manual = True
        self.skip_answer_validation = True
        self.mode = config.manual_mode_default
        self.separator = config.manual_mode_separator

    def _query(self, question: Question) -> str:
        options = _option_text(question)
        prompt = f"题目：{question.title}" + (f"\n选项：\n{options}" if options else "") + "\n答案："
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            return ""

    def query_all(self, questions: list[Question], delay: float = 0.0) -> list[str]:
        if self.mode != "batch" or not questions:
            return super().query_all(questions, delay)
        prompt = "\n".join(f"{index + 1}. {question.title}" for index, question in enumerate(questions))
        try:
            raw = input(f"请按顺序输入答案，用 {self.separator!r} 分隔：\n{prompt}\n答案：")
        except (EOFError, KeyboardInterrupt):
            return ["" for _ in questions]
        answers = [part.strip() for part in raw.split(self.separator) if part.strip()]
        return answers[: len(questions)] + [""] * max(0, len(questions) - len(answers))
