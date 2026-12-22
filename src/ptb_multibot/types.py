"""
types.py

The types of things need for this multibot will be here
"""

from typing import Any

from telegram.ext import Application, BasePersistence

#

type BotName = str
type BotToken = str
type TokenMap = dict[BotName, BotToken]

type BotApplication = Application[
    Any,
    Any,
    Any,
    Any,
    Any,
    Any,
]

type BotPersistence = BasePersistence[Any, Any, Any]
