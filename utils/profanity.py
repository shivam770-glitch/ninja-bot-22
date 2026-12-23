"""Profanity / scam-link detection engine (no discord dependency).

Catches: plain words, repeated letters (maaadarchoood), separators
(m.a.d.a.r.c.h.o.d / m_a_d_a_r), spaced letters (f u c k), leet (m@d@rch0d),
fancy unicode (𝓶𝓬) and Cyrillic homoglyphs.
Matching is token based, so 'analysis' / 'classic' / 'hello' are NOT flagged.
"""
from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
from urllib.parse import urlsplit

from utils.badwords import BAD_WORDS, GOOD_WORDS, PHISHING_DOMAINS, SAFE_WORDS

DATA_FILE = "data.json"

_LEET = {
    "@": "a", "4": "a", "3": "e", "1": "i", "!": "i", "|": "i", "0": "o",
    "$": "s", "5": "s", "7": "t", "+": "t", "8": "b", "9": "g",
    "(": "c", "<": "c", "#": "h", "€": "e", "ø": "o", "ß": "ss",
}
_HOMO = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "і": "i",
    "ї": "i", "ј": "j", "ё": "e", "у": "y", "к": "k", "п": "n", "н": "h",
    "в": "b", "м": "m", "д": "d", "ʍ": "m", "ʀ": "r", "ʜ": "h", "ʙ": "b",
    "ɢ": "g", "ɴ": "n", "ʟ": "l", "ᴘ": "p", "ᴛ": "t", "ᴋ": "k", "ꜰ": "f",
    "ꜱ": "s",
}
_INVISIBLE = {"\u200b", "\u200c", "\u200d", "\u200e", "\u200f", "\u00ad", "\ufeff"}
_EDGE = ".,!?:;\"'*_~`|-/\\"
_SEP = re.compile(r"[._\-*]+")
_URL = re.compile(r"(?:https?://|www\.)[^\s<>]+", re.I)
_BARE = re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)+\b", re.I)


def _pre(text: str) -> str:
    """Lowercase, strip fancy unicode / accents / invisible chars, map homoglyphs."""
    text = unicodedata.normalize("NFKD", text.lower())
    out = []
    for ch in text:
        if ch in _INVISIBLE or unicodedata.combining(ch):
            continue
        out.append(_HOMO.get(ch, ch))
    return "".join(out)


def _leet(s: str) -> str:
    return "".join(_LEET.get(c, c) for c in s)


def _tokens(text: str) -> list[str]:
    toks = []
    for raw in _pre(text).split():
        t = raw.strip(_EDGE)
        if t:
            toks.append(t)
    return toks


def _squash3(s: str) -> str:   # fuuuuck -> fuck
    return re.sub(r"(.)\1{2,}", r"\1", s)


def _squash2(s: str) -> str:   # maadarchod -> madarchod
    return re.sub(r"(.)\1+", r"\1", s)


class ProfanityEngine:
    def __init__(self, path: str = DATA_FILE):
        self.path = path
        self._lock = threading.Lock()
        self.data = self._load()
        self.rebuild()

    # ── persistence ──────────────────────────────────────────────
    def _load(self) -> dict:
        d = {}
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    d = json.load(f)
        except Exception as e:
            print(f"[profanity] data.json load error: {e}")
        d.setdefault("bad_words", [])
        d.setdefault("removed_words", [])
        d.setdefault("good_words", {})
        d.setdefault("settings", {})
        return d

    def save(self) -> None:
        with self._lock:
            try:
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=2)
                os.replace(tmp, self.path)
            except Exception as e:
                print(f"[profanity] data.json save error: {e}")

    # ── word normalisation ───────────────────────────────────────
    @staticmethod
    def norm_entry(word: str) -> str:
        toks = [_leet(t) for t in _tokens(word)]
        return " ".join(toks)

    def rebuild(self) -> None:
        removed = {self.norm_entry(w) for w in self.data["removed_words"]}
        raw = list(BAD_WORDS) + list(self.data["bad_words"])
        self.single: set[str] = set()
        self.single_long_squashed: set[str] = set()
        self.phrases: set[str] = set()
        for w in raw:
            n = self.norm_entry(w)
            if not n or n in removed:
                continue
            if " " in n:
                self.phrases.add(n)
            elif len(n) >= 2 and n not in SAFE_WORDS:
                self.single.add(n)
        # squashed matching only for long words (avoids ass->as, boobs->bobs)
        for n in self.single:
            s = _squash2(n)
            if len(s) >= 5:
                self.single_long_squashed.add(s)
        self.global_good = {self.norm_entry(w) for w in GOOD_WORDS}
        self.global_good |= {self.norm_entry(w) for w in self.data["good_words"].get("global", [])}
        self.phish = [p.lower() for p in PHISHING_DOMAINS]

    def guild_good(self, gid: int) -> set[str]:
        return {self.norm_entry(w) for w in self.data["good_words"].get(str(gid), [])}

    # ── settings ─────────────────────────────────────────────────
    def settings(self, gid: int) -> dict:
        s = self.data["settings"].setdefault(str(gid), {})
        s.setdefault("enabled", True)      # ON by default in every server
        s.setdefault("wl_users", [])
        s.setdefault("minutes", 10)
        return s

    # ── edit lists ───────────────────────────────────────────────
    def add_bad(self, word: str) -> bool:
        w = word.strip().lower()
        n = self.norm_entry(w)
        if not n:
            return False
        self.data["removed_words"] = [r for r in self.data["removed_words"] if self.norm_entry(r) != n]
        if w not in self.data["bad_words"]:
            self.data["bad_words"].append(w)
        self.rebuild(); self.save()
        return True

    def remove_bad(self, word: str) -> bool:
        w = word.strip().lower()
        n = self.norm_entry(w)
        if not n:
            return False
        self.data["bad_words"] = [b for b in self.data["bad_words"] if self.norm_entry(b) != n]
        if w not in self.data["removed_words"]:
            self.data["removed_words"].append(w)
        self.rebuild(); self.save()
        return True

    def add_good(self, gid: int, word: str) -> bool:
        w = word.strip().lower()
        if not self.norm_entry(w):
            return False
        lst = self.data["good_words"].setdefault(str(gid), [])
        if w not in lst:
            lst.append(w)
        self.save()
        return True

    def remove_good(self, gid: int, word: str) -> bool:
        lst = self.data["good_words"].get(str(gid), [])
        w = word.strip().lower()
        if w in lst:
            lst.remove(w)
            self.save()
            return True
        return False

    # ── detection ────────────────────────────────────────────────
    def _token_hit(self, base: str) -> str | None:
        variants = {base, _squash3(base)}
        if _SEP.search(base):
            joined = _SEP.sub("", base)
            variants |= {joined, _squash3(joined)}
        for v in variants:
            if v in self.single:
                return v
            sq = _squash2(v)
            if sq in self.single_long_squashed:
                return sq
        return None

    def check_text(self, text: str, gid: int = 0) -> str | None:
        """Return the matched bad word/phrase, or None if clean."""
        if not text or not text.strip():
            return None
        toks = _tokens(text)
        if not toks:
            return None
        bases = [_leet(t) for t in toks]

        good = self.global_good | (self.guild_good(gid) if gid else set())
        if " ".join(bases) in good:
            return None

        # per-token
        for raw, base in zip(toks, bases):
            if raw in SAFE_WORDS or base in SAFE_WORDS or base in good:
                continue
            hit = self._token_hit(base)
            if hit:
                return hit

        # runs of single letters: "f u c k"
        run = []
        for b in bases + [""]:
            if len(b) == 1:
                run.append(b)
                continue
            if len(run) >= 3:
                hit = self._token_hit("".join(run))
                if hit:
                    return hit
            run = []

        # multi-word phrases
        if self.phrases:
            squashed = [_squash3(b) for b in bases]
            padded = " " + " ".join(squashed) + " "
            for p in self.phrases:
                if f" {p} " in padded:
                    return p
        return None

    def check_links(self, text: str) -> str | None:
        """Return the phishing keyword if a link in the text matches the list."""
        low = text.lower()
        hosts = []
        url_matches = list(_URL.finditer(low))
        for match in url_matches:
            u = match.group(0)
            try:
                parsed = urlsplit(u if "://" in u else f"https://{u}")
                host = (parsed.hostname or "").rstrip(".").lower()
            except ValueError:
                continue
            if host:
                hosts.append(host)
        bare_text = _URL.sub(" ", low)
        hosts += _BARE.findall(bare_text)
        for h in hosts:
            h = h.lower().rstrip(".")
            for p in self.phish:
                if h == p or h.endswith(f".{p}") or p in h.split("."):
                    return p
        return None
