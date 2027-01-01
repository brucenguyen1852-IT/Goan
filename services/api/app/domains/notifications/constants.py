from enum import Enum


class DevicePlatform(str, Enum):
    ANDROID = "android"
    IOS = "ios"
    WEB = "web"


class CardSupport(str, Enum):
    LIVE = "live"
    REPLACE = "replace"
