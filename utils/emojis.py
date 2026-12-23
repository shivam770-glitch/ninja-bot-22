"""`from utils import emojis as E`  ->  E.SUCCESS, E.ERROR, E.PING ...

All emojis come from XEON/emojis.py, so custom emojis only need changing in one
place (emojis.json). An unknown name never crashes.
"""
from XEON.emojis import E as _MGR


def __getattr__(name: str) -> str:
    if name.startswith("__"):
        raise AttributeError(name)
    return _MGR[name]
