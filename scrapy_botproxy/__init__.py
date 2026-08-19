"""BotProxy downloader middleware for Scrapy.

BotProxy is an IP-rotating HTTP proxy. See https://botproxy.com
"""

from .middleware import (
    BOTPROXY_RETRY_CODES,
    DEFAULT_ENDPOINT,
    BotProxyMiddleware,
    BotProxyStatusMiddleware,
)
from .username import RESIDENTIAL, build_username

__version__ = "2.0.0"

__all__ = [
    "BotProxyMiddleware",
    "BotProxyStatusMiddleware",
    "BOTPROXY_RETRY_CODES",
    "DEFAULT_ENDPOINT",
    "RESIDENTIAL",
    "build_username",
    "__version__",
]
