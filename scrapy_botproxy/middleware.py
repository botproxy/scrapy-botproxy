"""Scrapy downloader middlewares for BotProxy."""

import base64
import logging

from scrapy.exceptions import IgnoreRequest, NotConfigured

from .username import build_username

__all__ = [
    "BotProxyMiddleware",
    "BotProxyStatusMiddleware",
    "BOTPROXY_RETRY_CODES",
    "DEFAULT_ENDPOINT",
]

logger = logging.getLogger(__name__)

#: The rotating proxy. Same host since 2017; `https://x.botproxy.net:8443` is
#: the TLS-wrapped variant, which Scrapy cannot use -- see the README.
DEFAULT_ENDPOINT = "http://x.botproxy.net:8080"

#: Exit IP the target saw. Absent for residential exits, which come from a
#: third-party pool and have no peer of ours to report.
PROXY_IP_HEADER = b"X-PROXY-IP"

#: Transient BotProxy failures worth retrying. Not in Scrapy's default
#: RETRY_HTTP_CODES, so users have to opt in -- see the README.
BOTPROXY_RETRY_CODES = [515, 520]

#: Refusals to fetch. Retrying re-spends nothing (556 is not billed) but never
#: succeeds either, because the decision is about the URL, not the moment.
BOTPROXY_REFUSED_CODES = {
    555: "blocked by BotProxy (blacklisted site or port, or free-trial restriction)",
    556: "blocked by a request filter on this proxy user",
}

#: Account-level problems. No amount of retrying fixes these, and each one
#: means every subsequent request will fail the same way.
BOTPROXY_ACCOUNT_CODES = {
    401: "proxy authentication failed -- check BOTPROXY_USER and BOTPROXY_PASSWORD",
    402: "payment required -- subscription suspended, or residential balance exhausted",
    403: "this proxy user was disabled automatically by the success-rate guard",
    407: "the proxy asked for credentials and did not get usable ones",
}


class BotProxyMiddleware:
    """Route requests through BotProxy, selecting geography and session.

    Install ahead of Scrapy's own HttpProxyMiddleware (750)::

        DOWNLOADER_MIDDLEWARES = {
            "scrapy_botproxy.BotProxyMiddleware": 100,
        }
    """

    def __init__(self, settings):
        if not settings.getbool("BOTPROXY_ENABLED", True):
            raise NotConfigured("BOTPROXY_ENABLED is False")

        self.user = settings.get("BOTPROXY_USER")
        self.password = settings.get("BOTPROXY_PASSWORD")
        if not self.user or not self.password:
            raise NotConfigured("BOTPROXY_USER and BOTPROXY_PASSWORD must be set")

        self.endpoint = settings.get("BOTPROXY_ENDPOINT", DEFAULT_ENDPOINT)
        self.location = settings.get("BOTPROXY_LOCATION")
        self.country = settings.get("BOTPROXY_COUNTRY")
        self.residential = settings.get("BOTPROXY_RESIDENTIAL")
        self.session = settings.get("BOTPROXY_SESSION")

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler.settings)

    # `spider` is optional rather than absent: Scrapy >= 2.17 calls without it
    # and deprecates middlewares that require it, while older versions pass it
    # as a keyword argument. This signature satisfies both.
    def process_request(self, request, spider=None):
        if request.meta.get("botproxy_disable"):
            return
        if "proxy" in request.meta:
            # Somebody else already routed this one; do not fight over it.
            return

        meta = request.meta
        username = build_username(
            self.user,
            location=meta.get("botproxy_location", self.location),
            country=meta.get("botproxy_country", self.country),
            residential=meta.get("botproxy_residential", self.residential),
            session=meta.get("botproxy_session", self.session),
        )
        creds = base64.b64encode(("%s:%s" % (username, self.password)).encode())
        request.meta["proxy"] = self.endpoint
        request.headers[b"Proxy-Authorization"] = b"Basic " + creds


class BotProxyStatusMiddleware:
    """Make BotProxy's own responses legible to a spider.

    Two jobs. It records the exit IP the target saw, and it stops Scrapy
    treating BotProxy's status codes as ordinary HTTP results -- a 402 for an
    exhausted residential balance looks like a site problem and would otherwise
    be retried until the crawl finishes, having fetched nothing.

    Install *after* RetryMiddleware (550) so it sees responses first --
    process_response runs in descending order::

        DOWNLOADER_MIDDLEWARES = {
            "scrapy_botproxy.BotProxyMiddleware": 100,
            "scrapy_botproxy.BotProxyStatusMiddleware": 560,
        }
    """

    def __init__(self, settings):
        self.raise_on_account_error = settings.getbool(
            "BOTPROXY_RAISE_ON_ACCOUNT_ERROR", True
        )
        self._reported = set()

    @classmethod
    def from_crawler(cls, crawler):
        o = cls(crawler.settings)
        o.crawler = crawler
        return o

    def process_response(self, request, response, spider=None):
        if request.meta.get("botproxy_disable") or "proxy" not in request.meta:
            return response

        proxy_ip = response.headers.get(PROXY_IP_HEADER)
        if proxy_ip:
            request.meta["botproxy_ip"] = proxy_ip.decode("ascii", "replace")

        status = response.status

        if status in BOTPROXY_REFUSED_CODES:
            # Deliberately IgnoreRequest rather than returning the response:
            # the URL will never be fetched, so letting it through as a real
            # response invites a spider to parse the refusal as page content.
            raise IgnoreRequest(
                "%s: %s (%s)"
                % (request.url, BOTPROXY_REFUSED_CODES[status], status)
            )

        if status in BOTPROXY_ACCOUNT_CODES:
            reason = BOTPROXY_ACCOUNT_CODES[status]
            # Once per status per run. The whole crawl is about to hit this,
            # and one clear line is more useful than one per request.
            if status not in self._reported:
                self._reported.add(status)
                logger.error("BotProxy %s: %s", status, reason)
            if self.raise_on_account_error:
                raise IgnoreRequest("BotProxy %s: %s" % (status, reason))

        return response
