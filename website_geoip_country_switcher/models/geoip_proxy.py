# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from collections.abc import Mapping
from types import SimpleNamespace


class GeoipCountryProxy(Mapping):
    """GeoIP proxy that replaces only the detected country.

    Every other GeoIP attribute (location, subdivisions, city, timezone...)
    and mapping key is delegated to the real :class:`odoo.http.GeoIP` object.
    """

    def __init__(self, real_geoip, country_code, country_name):
        self._real_geoip = real_geoip
        self._country_code = country_code
        self._country_name = country_name
        self._country = SimpleNamespace(
            iso_code=country_code,
            name=country_name,
            names={"en": country_name},
        )

    @property
    def country_code(self):
        return self._country_code

    @property
    def country_name(self):
        return self._country_name

    @property
    def country(self):
        return self._country

    def __getitem__(self, key):
        if key == "country_code":
            return self._country_code
        if key in ("country", "country_name"):
            return self._country_name
        return self._real_geoip[key]

    def __iter__(self):
        return iter(self._real_geoip)

    def __len__(self):
        return len(self._real_geoip)

    def __getattr__(self, name):
        return getattr(self._real_geoip, name)

    def __bool__(self):
        return True
