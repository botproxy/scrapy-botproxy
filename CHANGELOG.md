# Changelog

## 2.0.0

First release since 2017. The proxy endpoint is unchanged, so existing
configurations keep working, but BotProxy grew features the middleware could
not reach and two documented behaviours turned out never to have worked.

### Fixed

- **Per-request routing now works.** `Request.meta` overrides were documented
  in 1.0.1 but `process_request` never read them, so every request went out
  with the geography from `settings.py` no matter what the spider asked for.
  The keys are now `botproxy_country`, `botproxy_location`,
  `botproxy_session` and `botproxy_residential` — prefixed, where the old
  README had promised bare `country` and `location`.
- **`BOTPROXY_ENABLED` replaces `PROXYMESH_ENABLED`**, a leftover from the
  middleware this package was forked from. The old name never disabled
  anything, because nobody sets a ProxyMesh setting to use BotProxy.

### Added

- **Residential exits**: `BOTPROXY_RESIDENTIAL = True` for any region, or a
  country code. Note `RS` always means residential, never Serbia — reach a
  Serbian datacenter exit by its location code, `rs-bg`.
- **Sticky sessions**: `BOTPROXY_SESSION`, or `botproxy_session` per request.
  The same id keeps the same exit IP.
- **`BotProxyStatusMiddleware`**, which makes BotProxy's own status codes
  legible to Scrapy. Without it a 402 for an exhausted residential balance is
  retried until the crawl ends having fetched nothing, and a 556 refusal is
  handed to the spider as though it were page content.
- **`botproxy_ip` in `Request.meta`** — the exit IP the target saw, from the
  `X-PROXY-IP` header. Absent for residential exits, which have no IP of ours
  to report.
- `BOTPROXY_ENDPOINT`, for pointing at something other than the default.
- `BOTPROXY_RETRY_CODES` for `RETRY_HTTP_CODES`: BotProxy's transient failures
  (515, 520) are not in Scrapy's default list.

### Changed

- **Requires Python 3.9+ and Scrapy 2.0+.** 1.0.1 claimed Python 2.7 and
  Scrapy 1.4.
- Packaging moved from `setup.py` to `pyproject.toml`; the `pypandoc`
  conversion dance is gone, since PyPI has rendered Markdown for years.
- `process_request` takes `spider` as an optional argument. Scrapy 2.17
  deprecates middlewares that require it, while older versions still pass it;
  this signature satisfies both.
- Test suite added, run against current Scrapy on Python 3.9 through 3.13.

## 1.0.1 — 2017-12-18

Initial release.
