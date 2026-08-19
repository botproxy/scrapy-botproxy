import pytest

from scrapy_botproxy.username import build_username


class TestSelector:
    def test_plain_login_when_nothing_is_asked_for(self):
        assert build_username("pxu1000-0") == "pxu1000-0"

    def test_country_is_upper_cased(self):
        assert build_username("pxu1000-0", country="us") == "pxu1000-0+US"

    def test_location_is_lower_cased(self):
        assert build_username("pxu1000-0", location="US-FL") == "pxu1000-0+us-fl"

    def test_location_wins_over_country(self):
        """Location is the more specific of the two."""
        assert (
            build_username("pxu1000-0", location="us-fl", country="DE")
            == "pxu1000-0+us-fl"
        )


class TestResidential:
    def test_any_region(self):
        assert build_username("pxu1000-0", residential=True) == "pxu1000-0+RS"

    def test_specific_country(self):
        assert build_username("pxu1000-0", residential="us") == "pxu1000-0+RS-US"

    def test_residential_wins_over_geography(self):
        """Downgrading a residential request to datacenter would silently give
        the customer traffic they did not ask for."""
        assert (
            build_username("pxu1000-0", residential=True, country="US", location="us-fl")
            == "pxu1000-0+RS"
        )

    def test_serbia_is_a_location_not_a_country(self):
        """RS always means residential, never Serbia -- so a Serbian exit has
        to be addressed by its location code."""
        assert build_username("pxu1000-0", country="RS") == "pxu1000-0+RS"
        assert build_username("pxu1000-0", location="rs-bg") == "pxu1000-0+rs-bg"


class TestSession:
    def test_session_with_country(self):
        assert (
            build_username("pxu1000-0", country="US", session="123")
            == "pxu1000-0+US+123"
        )

    def test_session_with_location(self):
        assert (
            build_username("pxu1000-0", location="us-fl", session="123")
            == "pxu1000-0+us-fl+123"
        )

    def test_session_alone_keeps_the_empty_selector(self):
        """The server splits on '+' and reads the session from index 2, so the
        middle field cannot be omitted."""
        assert build_username("pxu1000-0", session="123") == "pxu1000-0++123"

    def test_session_with_residential(self):
        assert (
            build_username("pxu1000-0", residential=True, session="123")
            == "pxu1000-0+RS+123"
        )

    @pytest.mark.parametrize("blank", [None, ""])
    def test_blank_session_is_not_a_session(self, blank):
        assert build_username("pxu1000-0", country="US", session=blank) == "pxu1000-0+US"

    def test_numeric_session_is_accepted(self):
        assert build_username("pxu1000-0", session=123) == "pxu1000-0++123"
