from __future__ import annotations

import random
import re
from typing import Any

TRUE_VALUES = {"true", "t", "1", "对", "正确", "√", "是", "yes", "y"}
FALSE_VALUES = {"false", "f", "0", "错", "错误", "×", "x", "否", "no", "n", "不对", "不正确"}
JUDGE_TRUE_NORMALIZED = {"TRUE", "T", "1", "对", "正确", "√", "是", "YES", "Y"}
JUDGE_FALSE_NORMALIZED = {"FALSE", "F", "0", "错", "错误", "×", "X", "否", "NO", "N", "不对", "不正确"}

SEPARATORS = ["\n", ",", "，", "|", "\r", "\t", "#", "*", "-", "_", "+", "@", "~", "/", "\\", ".", "&", " ", "、"]
STRONG_SEPARATORS = ["\n", "|", "#", "\t", "\r"]


def cut(answer: str) -> list[str]:
    text = str(answer or "").strip()
    if not text:
        return []
    for separator in SEPARATORS:
        parts = [part.strip() for part in text.split(separator) if part.strip()]
        if len(parts) > 1:
            return parts
    return [text]


def check_single(answer: str) -> bool:
    text = str(answer or "").strip()
    if not text:
        return False
    return not any(len([part for part in text.split(sep) if part.strip()]) > 1 for sep in STRONG_SEPARATORS)


def check_multiple(answer: str) -> bool:
    return bool(cut(answer))


def check_judgement(answer: str, true_list: list[str] | None = None, false_list: list[str] | None = None) -> int:
    text = str(answer or "").strip().lower()
    if not text:
        return -1
    if text in TRUE_VALUES or text in {item.lower() for item in true_list or []}:
        return 1
    if text in FALSE_VALUES or text in {item.lower() for item in false_list or []}:
        return 0
    return -1


def check_answer(answer: str, question_type: str, provider: Any) -> bool:
    if getattr(provider, "is_manual", False) or getattr(provider, "skip_answer_validation", False):
        return True
    text = str(answer or "").strip()
    if not text:
        return False
    if question_type == "single":
        return check_single(text) and check_judgement(
            text, getattr(provider, "true_list", None), getattr(provider, "false_list", None)
        ) == -1
    if question_type == "multiple":
        return check_multiple(text) and check_judgement(
            text, getattr(provider, "true_list", None), getattr(provider, "false_list", None)
        ) == -1
    if question_type == "completion":
        return len(text) > 0
    if question_type == "judgement":
        return check_judgement(
            text, getattr(provider, "true_list", None), getattr(provider, "false_list", None)
        ) != -1
    return True


def random_answer(options: str, question_type: str) -> str:
    """Guess an answer from the available options when no provider answer exists."""
    if question_type == "judgement":
        return random.choice(["true", "false"])
    lines = [line.strip() for line in options.splitlines() if line.strip()]
    letters = [
        match.group(1).upper()
        for line in lines
        if (match := re.match(r"^([A-Za-z])", line))
    ]
    if not letters:
        return ""
    if question_type == "single":
        return random.choice(letters)
    if question_type == "multiple":
        count = random.randint(2, min(4, len(letters))) if len(letters) > 1 else 1
        return "".join(sorted(random.sample(letters, count)))
    return ""


def judgement_select(answer: str, true_list: list[str] | None = None, false_list: list[str] | None = None) -> bool:
    text = str(answer or "").strip().lower()
    if text in TRUE_VALUES or text in {item.lower() for item in true_list or []}:
        return True
    if text in FALSE_VALUES or text in {item.lower() for item in false_list or []}:
        return False
    return False


def normalize_answer_text(value: str) -> str:
    text = re.sub(r"\s+", "", str(value or "")).upper()
    if text in JUDGE_TRUE_NORMALIZED:
        return "TRUE"
    if text in JUDGE_FALSE_NORMALIZED:
        return "FALSE"
    if re.fullmatch(r"[A-Z0-9]+", text):
        return text
    text = re.sub(r"^[A-Z][\.、:：\)）]?", "", text)
    return re.sub(r"[，。.,、；;:：!！?？\-_/\\]", "", text)


def answer_to_field(question: Any, answer: str, provider: Any) -> str:
    """Convert a provider answer into the value submitted in answer{id}."""
    text = str(answer or "").strip()
    if not text:
        return ""
    if question.type == "judgement":
        return "true" if judgement_select(text, provider.true_list, provider.false_list) else "false"
    if question.type in {"single", "multiple"}:
        options = [option.strip() for option in question.options.splitlines() if option.strip()]
        entries: list[tuple[str, str]] = []
        for option in options:
            prefix = re.match(r"^([A-Za-z])\s*[\.、:：\)）]?\s*", option)
            letter = prefix.group(1).upper() if prefix else option[:1].upper()
            cleaned = re.sub(r"^[A-Za-z][\.、:：\)）]?\s*", "", option).strip()
            entries.append((cleaned, letter))
        candidates = cut(text)
        matched: list[str] = []
        for candidate in candidates:
            bare = candidate.strip().upper()
            if re.fullmatch(r"[A-Za-z]", bare):
                if any(letter == bare for _, letter in entries):
                    matched.append(bare)
                    continue
            normalized = re.sub(r"^[A-Za-z][\.、:：\)）]?\s*", "", candidate).strip()
            exact = next((letter for cleaned, letter in entries if cleaned and cleaned == normalized), None)
            if exact:
                matched.append(exact)
                continue
            substring = next(
                (
                    letter
                    for cleaned, letter in entries
                    if normalized and (normalized in cleaned or cleaned in normalized)
                ),
                None,
            )
            if substring:
                matched.append(substring)
        if not matched:
            return ""
        unique = sorted(set(matched))
        if question.type == "single":
            return unique[0]
        return "".join(unique)
    return text
