"""Building the proxy username.

BotProxy selects behaviour from the proxy username rather than from headers,
which is the only lever a client has::

    <login>[+<selector>][+<session_id>]

The selector is a country code, a location code, or a residential request.
This lives in its own module because it is the part worth testing exhaustively
-- everything else in the package is plumbing.
"""

__all__ = ["build_username", "RESIDENTIAL"]

#: Sentinel for ``BOTPROXY_RESIDENTIAL`` / ``botproxy_residential`` meaning
#: "residential, any region".
RESIDENTIAL = "RS"


def _selector(location=None, country=None, residential=None):
    """The middle field of the username, or '' for "no preference".

    Residential wins over location and country: it is the more specific and
    more expensive request, and silently downgrading it to a datacenter exit
    would bill the customer for traffic they did not ask for.
    """
    if residential:
        # `residential=True` means any region; a string means a country.
        if residential is True:
            return RESIDENTIAL
        return "%s-%s" % (RESIDENTIAL, str(residential).upper())
    if location:
        # Location codes carry the "-" that distinguishes them from countries
        # on the server side, so they are passed through lower-cased.
        return str(location).lower()
    if country:
        return str(country).upper()
    return ""


def build_username(login, location=None, country=None, residential=None, session=None):
    """Assemble the proxy username BotProxy expects.

    >>> build_username("pxu1000-0", country="US")
    'pxu1000-0+US'
    >>> build_username("pxu1000-0", location="us-fl", session="42")
    'pxu1000-0+us-fl+42'
    >>> build_username("pxu1000-0", session="42")
    'pxu1000-0++42'
    >>> build_username("pxu1000-0", residential=True)
    'pxu1000-0+RS'
    >>> build_username("pxu1000-0", residential="us")
    'pxu1000-0+RS-US'

    Note that a session with no geography still needs the empty middle field:
    the server splits on "+" and reads the session from index 2.
    """
    selector = _selector(location=location, country=country, residential=residential)
    if session is not None and str(session) != "":
        return "%s+%s+%s" % (login, selector, session)
    if selector:
        return "%s+%s" % (login, selector)
    return login
