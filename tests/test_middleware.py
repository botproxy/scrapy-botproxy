import base64

import pytest
from scrapy import Request, Spider
from scrapy.exceptions import IgnoreRequest, NotConfigured
from scrapy.http import Response
from scrapy.settings import Settings

from scrapy_botproxy import BotProxyMiddleware, BotProxyStatusMiddleware

BASE = {"BOTPROXY_USER": "pxu1000-0", "BOTPROXY_PASSWORD": "secret"}


class FakeCrawler:
    """Just enough crawler for from_crawler().

    Deliberately not scrapy.utils.test.get_crawler: that helper requires an
    installed Twisted reactor on some Scrapy versions and none on others, which
    makes the suite fail for reasons that have nothing to do with this package.
    Both middlewares read only `crawler.settings`.
    """

    def __init__(self, settings):
        self.settings = settings


def make(cls, **settings):
    merged = dict(BASE)
    merged.update(settings)
    return cls.from_crawler(FakeCrawler(Settings(merged)))


def username_of(request):
    header = request.headers[b"Proxy-Authorization"]
    return base64.b64decode(header.split(b" ", 1)[1]).decode().split(":")[0]


class TestConfiguration:
    def test_credentials_are_required(self):
        with pytest.raises(NotConfigured):
            BotProxyMiddleware.from_crawler(FakeCrawler(Settings()))

    def test_password_alone_is_not_enough(self):
        with pytest.raises(NotConfigured):
            BotProxyMiddleware.from_crawler(
                FakeCrawler(Settings({"BOTPROXY_USER": "u"}))
            )

    def test_botproxy_enabled_false_disables_the_middleware(self):
        """The setting used to be spelled PROXYMESH_ENABLED, inherited from the
        middleware this was forked from, so it never did anything."""
        with pytest.raises(NotConfigured):
            make(BotProxyMiddleware, BOTPROXY_ENABLED=False)


class TestRouting:
    def test_sets_proxy_and_credentials(self):
        mw = make(BotProxyMiddleware)
        req = Request("https://example.com")
        mw.process_request(req)
        assert req.meta["proxy"] == "http://x.botproxy.net:8080"
        assert username_of(req) == "pxu1000-0"

    def test_endpoint_is_overridable(self):
        mw = make(BotProxyMiddleware, BOTPROXY_ENDPOINT="http://localhost:8080")
        req = Request("https://example.com")
        mw.process_request(req)
        assert req.meta["proxy"] == "http://localhost:8080"

    def test_botproxy_disable_bypasses_the_proxy(self):
        mw = make(BotProxyMiddleware)
        req = Request("https://example.com", meta={"botproxy_disable": True})
        mw.process_request(req)
        assert "proxy" not in req.meta

    def test_an_existing_proxy_is_left_alone(self):
        mw = make(BotProxyMiddleware)
        req = Request("https://example.com", meta={"proxy": "http://other:3128"})
        mw.process_request(req)
        assert req.meta["proxy"] == "http://other:3128"
        assert b"Proxy-Authorization" not in req.headers

    def test_settings_supply_the_defaults(self):
        mw = make(BotProxyMiddleware, BOTPROXY_COUNTRY="DE", BOTPROXY_SESSION="s1")
        req = Request("https://example.com")
        mw.process_request(req)
        assert username_of(req) == "pxu1000-0+DE+s1"

    def test_accepts_the_deprecated_spider_argument(self):
        """Scrapy >= 2.17 calls without it; older versions pass it."""
        mw = make(BotProxyMiddleware)
        req = Request("https://example.com")
        mw.process_request(req, Spider("t"))
        assert "proxy" in req.meta


class TestPerRequestOverrides:
    """The README promised these from 1.0.1 but process_request never read
    them, so per-request routing silently did nothing."""

    @pytest.mark.parametrize(
        "meta,expected",
        [
            ({"botproxy_country": "FR"}, "pxu1000-0+FR"),
            ({"botproxy_location": "us-ny"}, "pxu1000-0+us-ny"),
            ({"botproxy_session": "42"}, "pxu1000-0++42"),
            ({"botproxy_residential": True}, "pxu1000-0+RS"),
            ({"botproxy_residential": "gb"}, "pxu1000-0+RS-GB"),
            (
                {"botproxy_country": "FR", "botproxy_session": "42"},
                "pxu1000-0+FR+42",
            ),
        ],
    )
    def test_meta_selects_routing(self, meta, expected):
        mw = make(BotProxyMiddleware)
        req = Request("https://example.com", meta=meta)
        mw.process_request(req)
        assert username_of(req) == expected

    def test_meta_overrides_the_setting(self):
        mw = make(BotProxyMiddleware, BOTPROXY_COUNTRY="DE")
        req = Request("https://example.com", meta={"botproxy_country": "FR"})
        mw.process_request(req)
        assert username_of(req) == "pxu1000-0+FR"


def response_for(request, status, headers=None):
    return Response(request.url, status=status, headers=headers or {}, request=request)


def proxied_request(**meta):
    req = Request("https://example.com", meta=meta)
    req.meta["proxy"] = "http://x.botproxy.net:8080"
    return req


class TestStatusMiddleware:
    def test_records_the_exit_ip(self):
        mw = make(BotProxyStatusMiddleware)
        req = proxied_request()
        resp = response_for(req, 200, {"X-PROXY-IP": "203.0.113.7"})
        assert mw.process_response(req, resp) is resp
        assert req.meta["botproxy_ip"] == "203.0.113.7"

    def test_missing_exit_ip_is_fine(self):
        """Residential exits report no IP -- they are not ours to report."""
        mw = make(BotProxyStatusMiddleware)
        req = proxied_request()
        mw.process_response(req, response_for(req, 200))
        assert "botproxy_ip" not in req.meta

    @pytest.mark.parametrize("status", [555, 556])
    def test_refusals_are_not_returned_as_content(self, status):
        """The URL was never fetched; handing the body to a spider invites it
        to be parsed as the page."""
        mw = make(BotProxyStatusMiddleware)
        req = proxied_request()
        with pytest.raises(IgnoreRequest):
            mw.process_response(req, response_for(req, status))

    @pytest.mark.parametrize("status", [401, 402, 403, 407])
    def test_account_problems_stop_the_request(self, status):
        mw = make(BotProxyStatusMiddleware)
        req = proxied_request()
        with pytest.raises(IgnoreRequest):
            mw.process_response(req, response_for(req, status))

    def test_account_problems_can_be_left_to_the_spider(self):
        mw = make(BotProxyStatusMiddleware, BOTPROXY_RAISE_ON_ACCOUNT_ERROR=False)
        req = proxied_request()
        resp = response_for(req, 402)
        assert mw.process_response(req, resp) is resp

    def test_account_problems_are_logged_once(self, caplog):
        mw = make(BotProxyStatusMiddleware, BOTPROXY_RAISE_ON_ACCOUNT_ERROR=False)
        for _ in range(3):
            req = proxied_request()
            mw.process_response(req, response_for(req, 402))
        messages = [r.getMessage() for r in caplog.records]
        assert sum("BotProxy 402" in m for m in messages) == 1

    def test_ordinary_statuses_pass_through(self):
        mw = make(BotProxyStatusMiddleware)
        req = proxied_request()
        for status in (200, 404, 429, 500, 502, 520):
            resp = response_for(req, status)
            assert mw.process_response(req, resp) is resp

    def test_unproxied_responses_are_ignored(self):
        """A request that bypassed BotProxy must not be judged by its rules."""
        mw = make(BotProxyStatusMiddleware)
        req = Request("https://example.com")
        resp = response_for(req, 555)
        assert mw.process_response(req, resp) is resp
