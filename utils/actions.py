"""Reaction-GIF action commands (kill, hug, slap, dance ...).

Single source of truth: cogs/fun.py builds the commands from this table and
the help menus / usage hints read it too, so adding a line here is all it takes
to add a new command.

Fields: nekos.best category, waifu.pics category, icon, target required?,
sentence ({a} = author, {b} = target), sentence without a target, description.
GIFs are fetched from nekos.best first, then waifu.pics (see cogs/fun.py).
"""
from __future__ import annotations

from typing import NamedTuple


class Action(NamedTuple):
    nekos: str | None
    waifu: str | None
    icon: str
    required: bool
    text: str
    self_text: str
    desc: str


ACTIONS: dict[str, Action] = {
    # name        nekos        waifu        icon  target?  sentence                                   self sentence                                                  description
    "kill":      Action(None,       "kill",      "🔪", True,  "{a} eliminated {b}!",                     "{a} tried to eliminate themselves... but respawned instantly.", "Playfully eliminate someone."),
    "slap":      Action("slap",     "slap",      "👋", True,  "{a} slapped {b}!",                        "{a} slapped themselves. Why though?",                          "Slap someone with a GIF."),
    "hug":       Action("hug",      "hug",       "🤗", True,  "{a} gave {b} a big hug!",                 "{a} hugged themselves. Here, have a virtual hug!",             "Give someone a warm hug."),
    "kiss":      Action("kiss",     "kiss",      "💋", True,  "{a} kissed {b}!",                         "{a} kissed the air. Lonely vibes.",                            "Kiss someone."),
    "pat":       Action("pat",      "pat",       "🫳", True,  "{a} patted {b} on the head!",             "{a} patted themselves. Good job!",                             "Pat someone on the head."),
    "punch":     Action("punch",    None,        "👊", True,  "{a} punched {b}!",                        "{a} punched themselves. Ouch!",                                "Punch someone."),
    "bite":      Action("bite",     "bite",      "🦷", True,  "{a} bit {b}!",                            "{a} bit themselves. Weird flex.",                              "Bite someone."),
    "bonk":      Action(None,       "bonk",      "🔨", True,  "{a} bonked {b}! Go to horny jail.",       "{a} bonked themselves. Self-discipline!",                      "Bonk someone."),
    "cuddle":    Action("cuddle",   "cuddle",    "🫂", True,  "{a} cuddled {b}!",                        "{a} cuddled a pillow.",                                        "Cuddle with someone."),
    "lick":      Action(None,       "lick",      "👅", True,  "{a} licked {b}!",                         "{a} licked themselves. Eww.",                                  "Lick someone."),
    "poke":      Action("poke",     "poke",      "👉", True,  "{a} poked {b}!",                          "{a} poked themselves.",                                        "Poke someone."),
    "tickle":    Action("tickle",   None,        "🪶", True,  "{a} tickled {b}!",                        "{a} tickled themselves. It doesn't work, right?",              "Tickle someone."),
    "yeet":      Action("yeet",     "yeet",      "🚀", True,  "{a} yeeted {b} into orbit!",              "{a} yeeted themselves. Sayonara!",                             "Yeet someone into orbit."),
    "shoot":     Action("shoot",    None,        "🔫", True,  "{a} shot {b}!",                           "{a} shot at the air... and missed.",                           "Shoot someone (playfully)."),
    "bully":     Action(None,       "bully",     "😈", True,  "{a} is bullying {b}!",                    "{a} is bullying themselves. Be kind to yourself!",             "Bully someone (playfully)."),
    "baka":      Action("baka",     None,        "😡", True,  "{a} called {b} a baka!",                  "{a} called themselves a baka.",                                "Call someone a baka."),
    "glomp":     Action(None,       "glomp",     "🤗", True,  "{a} glomped {b}!",                        "{a} glomped the air.",                                         "Glomp someone."),
    "highfive":  Action("highfive", "highfive",  "🙌", True,  "{a} high-fived {b}!",                     "{a} high-fived the air. Awkward...",                           "High-five someone."),
    "handhold":  Action("handhold", "handhold",  "🤝", True,  "{a} is holding hands with {b}!",          "{a} is holding their own hand. Aww.",                          "Hold someone's hand."),
    "nom":       Action("nom",      "nom",       "😋", True,  "{a} nommed {b}!",                         "{a} is nomming on something tasty.",                           "Nom on someone."),
    "feed":      Action("feed",     None,        "🍙", True,  "{a} fed {b}!",                            "{a} is eating alone.",                                         "Feed someone."),
    "peck":      Action("peck",     None,        "😘", True,  "{a} gave {b} a little peck!",             "{a} pecked the air.",                                          "Give someone a little peck."),
    "blush":     Action("blush",    "blush",     "😳", False, "{a} is blushing because of {b}!",         "{a} is blushing!",                                             "Blush because of someone."),
    "wave":      Action("wave",     "wave",      "👋", False, "{a} waved at {b}!",                       "{a} is waving at everyone!",                                   "Wave at someone."),
    "dance":     Action("dance",    "dance",     "💃", False, "{a} is dancing with {b}!",                "{a} is dancing!",                                              "Dance (with someone)."),
    "cry":       Action("cry",      "cry",       "😢", False, "{a} is crying because of {b}!",           "{a} is crying.",                                               "Cry (because of someone)."),
    "smile":     Action("smile",    "smile",     "😊", False, "{a} smiled at {b}!",                      "{a} is smiling!",                                              "Smile (at someone)."),
    "wink":      Action("wink",     "wink",      "😉", False, "{a} winked at {b}!",                      "{a} winked.",                                                  "Wink (at someone)."),
    "happy":     Action("happy",    "happy",     "😄", False, "{a} is happy with {b}!",                  "{a} is happy!",                                                "Show you are happy."),
    "smug":      Action("smug",     "smug",      "😏", False, "{a} is smug at {b}!",                     "{a} is feeling smug.",                                         "Look smug."),
    "cringe":    Action(None,       "cringe",    "😬", False, "{a} cringed at {b}!",                     "{a} is cringing.",                                             "Cringe (at someone)."),
    "laugh":     Action("laugh",    None,        "😂", False, "{a} is laughing at {b}!",                 "{a} is laughing!",                                             "Laugh (at someone)."),
    "facepalm":  Action("facepalm", None,        "🤦", False, "{a} facepalmed because of {b}!",          "{a} facepalmed.",                                              "Facepalm."),
    "stare":     Action("stare",    None,        "👀", False, "{a} is staring at {b}!",                  "{a} is staring into the void.",                                "Stare at someone."),
    "pout":      Action("pout",     None,        "😤", False, "{a} is pouting at {b}!",                  "{a} is pouting.",                                              "Pout (at someone)."),
    "sleep":     Action("sleep",    None,        "😴", False, "{a} is sleeping next to {b}.",            "{a} is sleeping. Shh...",                                      "Go to sleep."),
    "run":       Action("run",      None,        "🏃", False, "{a} is running away from {b}!",           "{a} is running!",                                              "Run away."),
    "shrug":     Action("shrug",    None,        "🤷", False, "{a} shrugged at {b}.",                    "{a} shrugged.",                                                "Shrug."),
}


def usage(name: str) -> str:
    """'hug <member>' or 'wave [member]'."""
    return f"{name} {'<member>' if ACTIONS[name].required else '[member]'}"
