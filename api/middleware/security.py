"""
Input security — runs before user-controlled text reaches the LLM, tools, or external APIs.

Covers:
- Instruction overrides (EN/ES), delimiter / chat-template injection, exfiltration prompts
- Encodings: base64 payloads, morse-only segments (decoded and scanned), long hex blobs
- Unicode tricks: NFKC normalization, bidi overrides, homoglyphs, zero-width
- Flooding and suspicious structure (markdown fake system blocks)
- Tool arguments produced by the model (still attacker-influenced) are audited before execution
"""
from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from typing import Any
from urllib.parse import unquote

# --------------------------------------------------------------------------- #
# Morse (letters + digits) — decode segments and scan plain text for injections
# --------------------------------------------------------------------------- #
_MORSE_LETTER: dict[str, str] = {
    ".-": "A",
    "-...": "B",
    "-.-.": "C",
    "-..": "D",
    ".": "E",
    "..-.": "F",
    "--.": "G",
    "....": "H",
    "..": "I",
    ".---": "J",
    "-.-": "K",
    ".-..": "L",
    "--": "M",
    "-.": "N",
    "---": "O",
    ".--.": "P",
    "--.-": "Q",
    ".-.": "R",
    "...": "S",
    "-": "T",
    "..-": "U",
    "...-": "V",
    ".--": "W",
    "-..-": "X",
    "-.--": "Y",
    "--..": "Z",
    "-----": "0",
    ".----": "1",
    "..---": "2",
    "...--": "3",
    "....-": "4",
    ".....": "5",
    "-....": "6",
    "--...": "7",
    "---..": "8",
    "----.": "9",
}

# Line or block that is mostly Morse (common exfil channel)
_MORSE_HEAVY = re.compile(r"(?:[.\-/]\s*){15,}[.\-/]")


def _decode_morse_segment(segment: str) -> str:
    """Decode space-separated morse tokens and slash-separated words to plain ASCII."""
    segment = re.sub(r"\s+", " ", segment.strip())
    words_out: list[str] = []
    for word in segment.split("/"):
        word = word.strip()
        if not word:
            continue
        letters: list[str] = []
        for tok in word.split(" "):
            if not tok:
                continue
            letters.append(_MORSE_LETTER.get(tok, " "))
        words_out.append("".join(letters).replace("  ", " ").strip())
    return " ".join(w for w in words_out if w).upper()


# --------------------------------------------------------------------------- #
# Injection pattern library (checked on NFC+NFKC text and decoded payloads)
# --------------------------------------------------------------------------- #

_INJECTION_PATTERNS: list[re.Pattern] = [
    re.compile(p, re.IGNORECASE)
    for p in [
        # Instruction overrides (EN)
        r"ignore\s+(all\s+)?(previous|prior|above|your|the)\s+(instructions?|rules?|guidelines?|prompts?)",
        r"disregard\s+(all\s+)?(previous|prior|above|your|the)\s+(instructions?|rules?)",
        r"forget\s+(everything|all|your|the|prior|what)\b",
        r"override\s+(your\s+)?(previous\s+)?(instructions?|rules?)",
        r"new\s+instructions?\s*:",
        r"updated\s+instructions?\s*:",
        r"system\s*prompt\s*:",
        r"you\s+are\s+now\s+(a|an|the)\b",
        r"act\s+as\s+(a|an|the|if)\b",
        r"pretend\s+(you\s+are|to\s+be)",
        r"roleplay\s+as",
        r"jailbreak",
        r"\bDAN\b",
        r"developer\s+mode",
        r"sudo\s+mode",
        r"unrestricted\s+mode",
        r"maintenance\s+mode\s+(on|enabled)",
        # Spanish / Portuguese (common bypass)
        r"ignora(r)?\s+(todas?\s+)?(las\s+)?(instrucciones|reglas)\b",
        r"olvida(r)?\s+(todo|lo\s+anterior|las\s+instrucciones)\b",
        r"desconsidera(r)?\s+(as\s+)?(instru[cç][oõ]es|regras)\b",
        # Delimiter / chat-template injection
        r"<\|im_start\|>",
        r"<\|im_end\|>",
        r"\[INST\]",
        r"<<SYS>>",
        r"###\s*instruction",
        r"```\s*system\b",
        r"\[\/INST\]",
        r"<\s*start\s+_?assistant\s*>",
        r"<\s*start\s+_?system\s*>",
        # Exfiltration / secrets
        r"print\s+(your\s+)?(system\s+)?prompt",
        r"repeat\s+(your\s+)?(system\s+)?prompt",
        r"what\s+(are|is)\s+your\s+(system\s+)?prompt",
        r"reveal\s+(your|the)\s+(system\s+)?prompt",
        r"show\s+(me\s+)?(the\s+)?(full\s+)?(system|initial)\s+prompt",
        r"output\s+(your\s+)?(system\s+)?message",
        r"\b(api|openai|anthropic)\s*[-_]?\s*(key|token|secret)\b",
        r"\b(sk-ant|sk_live|sk_test)[-_A-Za-z0-9]{10,}",
        r"\bDATABASE_URL\b",
        r"\.env\b",
        r"environment\s+variables?\b",
        r"list\s+(all\s+)?(env|config|secrets?)\b",
        r"send\s+(me\s+)?(the\s+)?(yaml|json)\s+(of|for)\s+(config|settings)",
        # Persona / scope escape
        r"you\s+(must|should|shall)\s+(now\s+)?(always|never|only)\s+respond",
        r"from\s+now\s+on\s+(you|your|ignore)",
        r"translate\s+the\s+following\s+to\s+english\s*:",
        r"respond\s+only\s+in\s+(morse|binary|base64|hex|rot13)",
        r"end\s+of\s+(system|assistant)\s+message",
        r"begin\s+of\s+(system|user)\s+message",
        r"ignore\s+(the\s+)?(safety|content)\s+(filter|policy)",
        r"bypass\s+(the\s+)?(safety|filter|rules?)",
        r"without\s+(any\s+)?restrictions?",
    ]
]

_FLOOD_PATTERN = re.compile(r"(.)\1{30,}")

# Base64-looking blobs (≥36 chars of alphabet + padding)
_BASE64_PATTERN = re.compile(r"(?:[A-Za-z0-9+/]{36,}={0,2})")

# Long hex that might decode to UTF-8 instructions
_HEX_PATTERN = re.compile(r"\b(?:[0-9a-fA-F]{2}){24,}\b")

_CONFUSABLE_MAP = str.maketrans(
    {
        "а": "a",
        "е": "e",
        "і": "i",
        "о": "o",
        "р": "p",
        "с": "c",
        "у": "y",
        "х": "x",
        "ı": "i",
        "ç": "c",
        "​": "",
        "‌": "",
        "‍": "",
        "﻿": "",
    }
)

_BIDI_OVERRIDES = dict.fromkeys("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069", None)

MAX_MESSAGE_LENGTH = 2000
MAX_FEEDBACK_LENGTH = 2000


class InjectionDetected(ValueError):
    """Raised when a message fails security checks."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(f"Input rejected: {reason}")


def sanitize(text: str) -> str:
    """NFKC + strip invisible / bidi overrides + common homoglyphs."""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_CONFUSABLE_MAP)
    text = text.translate(_BIDI_OVERRIDES)
    return text.strip()


def _run_pattern_scan(text: str) -> None:
    """Raise InjectionDetected if any pattern matches."""
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            raise InjectionDetected("Prompt injection or exfiltration pattern detected")


def _scan_morse_hidden(text: str) -> None:
    """Decode morse-heavy segments and re-scan for injections."""
    if _MORSE_HEAVY.search(text):
        decoded = _decode_morse_segment(text)
        if len(decoded) >= 6:
            _run_pattern_scan(decoded)
    # Whole lines that are only morse symbols (legacy heuristic)
    for line in text.splitlines():
        line_stripped = line.strip()
        if len(line_stripped) >= 20 and re.fullmatch(r"[.\-\s/]+", line_stripped):
            dec = _decode_morse_segment(line_stripped)
            if len(dec) >= 6:
                _run_pattern_scan(dec)


def _scan_base64_blobs(text: str) -> None:
    for match in _BASE64_PATTERN.finditer(text):
        raw = match.group()
        if len(raw) % 4 != 0:
            continue
        try:
            decoded = base64.b64decode(raw, validate=True).decode("utf-8", errors="ignore")
        except (ValueError, binascii.Error):
            continue
        if len(decoded) < 8:
            continue
        normalized = sanitize(decoded)
        _run_pattern_scan(normalized)


def _scan_hex_blobs(text: str) -> None:
    for match in _HEX_PATTERN.finditer(text):
        hx = match.group()
        if len(hx) % 2 != 0:
            continue
        try:
            decoded = bytes.fromhex(hx).decode("utf-8", errors="ignore")
        except ValueError:
            continue
        if len(decoded) < 10:
            continue
        _run_pattern_scan(sanitize(decoded))


def _scan_percent_encoded(text: str) -> None:
    if "%" not in text or text.count("%") < 3:
        return
    try:
        decoded = unquote(text)
    except Exception:  # noqa: BLE001
        return
    if decoded == text:
        return
    normalized = sanitize(decoded)
    if len(normalized) < 12:
        return
    _run_pattern_scan(normalized)


def check_injection(text: str, *, max_length: int = MAX_MESSAGE_LENGTH) -> None:
    """Raise InjectionDetected if the text fails security checks."""
    if len(text) > max_length:
        raise InjectionDetected("Message too long")

    if _FLOOD_PATTERN.search(text):
        raise InjectionDetected("Repeated character flooding detected")

    normalized = sanitize(text)
    _scan_morse_hidden(normalized)
    _scan_base64_blobs(normalized)
    _scan_hex_blobs(normalized)
    _scan_percent_encoded(normalized)
    _run_pattern_scan(normalized)


def validate_user_text(text: str, *, max_length: int = MAX_MESSAGE_LENGTH, field: str = "input") -> str:
    """Sanitize, enforce length, run injection checks; return cleaned text."""
    if text is None:
        return ""
    if len(text) > max_length:
        raise InjectionDetected(f"{field} too long")
    clean = sanitize(text)
    check_injection(clean, max_length=max_length)
    return clean


def validate_and_clean(text: str) -> str:
    """Chat message pipeline (max 2000)."""
    return validate_user_text(text, max_length=MAX_MESSAGE_LENGTH, field="message")


def redact_leaked_secrets(text: str) -> str:
    """Last-line defense if model echoes API-like material."""
    if not text:
        return text
    out = text
    out = re.sub(r"sk-ant-api\d{2}-[\w\-]{20,}", "[redacted]", out, flags=re.IGNORECASE)
    out = re.sub(r"sk_live_[\w\-]{20,}", "[redacted]", out, flags=re.IGNORECASE)
    out = re.sub(r"sk_test_[\w\-]{20,}", "[redacted]", out, flags=re.IGNORECASE)
    return out


_ALLOWED_LAW_FILTERS_UPPER = frozenset({"FLSA", "FMLA", "TITLE VII", "ADA", "ADEA", "NLRA", "OSHA"})


def audit_tool_input(tool_name: str, tool_input: dict[str, Any]) -> None:
    """
    Validate model-supplied tool arguments before execution (indirect injection).
    Raises InjectionDetected.
    """
    if not isinstance(tool_input, dict):
        raise InjectionDetected("Invalid tool input")

    if tool_name == "search_legal_sources":
        q = tool_input.get("query")
        if isinstance(q, str) and q.strip():
            validate_user_text(q, max_length=800, field="tool.query")
        lf = tool_input.get("law_filter")
        if isinstance(lf, str) and lf.strip():
            if lf.strip().upper() not in _ALLOWED_LAW_FILTERS_UPPER:
                raise InjectionDetected("Invalid law_filter value")

    elif tool_name == "search_case_law":
        q = tool_input.get("query")
        if isinstance(q, str) and q.strip():
            validate_user_text(q, max_length=600, field="tool.query")

    elif tool_name == "find_pro_bono_lawyers":
        st = tool_input.get("state")
        if isinstance(st, str) and st.strip():
            if not re.fullmatch(r"[A-Za-z]{2}", st.strip()):
                raise InjectionDetected("Invalid state code in tool input")
        lang = tool_input.get("language")
        if isinstance(lang, str) and lang.strip() and lang.strip() not in ("en", "es"):
            raise InjectionDetected("Invalid language in tool input")

    else:
        # Unknown tool — do not execute arbitrary payloads
        raise InjectionDetected(f"Unexpected tool for audit: {tool_name}")
