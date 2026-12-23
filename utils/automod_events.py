"""Event key -> display label used in AutoMod / moderation logs."""

AUTOMOD_EVENT_MAP = {
    "gali":       "Anti badwords",
    "links":      "Anti link",
    "spam":       "Anti spam",
    "caps":       "Anti caps",
    "phishing":   "Anti phishing",
    "mentions":   "Anti mass mention",
    "emoji":      "Anti emoji spam",
    "everyone":   "Anti everyone ping",
    "attachment": "Anti file spam",
    "sticker":    "Anti sticker spam",
    "zalgo":      "Anti zalgo",
    "repeat":     "Anti repeat",
    "Ban":        "Mass Ban",
    "Kick":       "Kick",
    "Warn":       "Warning",
    "Unban":      "Unban",
    "Timeout":    "Timeout",
    "Softban":    "Soft Ban",
    "Mute":       "Mute",
    "Unmute":     "Unmute",
    "Chat Ban":   "Chat Ban",
    "Quarantine": "Quarantine",
    "Nuke":       "Channel Nuke",
}


def event_label(key: str) -> str:
    return AUTOMOD_EVENT_MAP.get(key, key)


# ── Timeout announcement line ──────────────────────────────────────────
# filter / event  ->  word shown in "baap ke server pe <word> dega ..."
TIMEOUT_WORD = {
    # profanity cog event keys
    "gali": "gali",
    "phishing": "link",
    "links": "link",
    "spam": "spam",
    # classic automod filter names
    "Anti Spam": "spam",
    "Similar Message Spam": "spam",
    "Character Limit Spam": "spam",
    "New Line Spam": "spam",
    "Anti Emoji Spam": "spam",
    "Anti Attachment Spam": "spam",
    "Anti Zalgo Spam": "spam",
    "Anti Link": "link",
    "Anti Invites": "link",
    "Anti NSFW Link": "link",
    "Blacklist Word": "gali",
}


def fmt_duration(minutes: int) -> str:
    """7 -> '7m', 90 -> '1h 30m', 1500 -> '1d 1h'."""
    minutes = int(minutes)
    if minutes < 60:
        return f"{minutes}m"
    if minutes < 1440:
        h, m = divmod(minutes, 60)
        return f"{h}h" + (f" {m}m" if m else "")
    d, rem = divmod(minutes, 1440)
    h = rem // 60
    return f"{d}d" + (f" {h}h" if h else "")


def timeout_line(mention: str, key: str, minutes: int) -> str:
    word = TIMEOUT_WORD.get(key) or key.lower().replace("anti ", "")
    return f"{mention} was timed out for **{fmt_duration(minutes)}** - reason: {word}."
