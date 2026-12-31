# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "Website GeoIP Country Switcher",
    "version": "18.0.1.0.0",
    "category": "Website",
    "summary": "Developer-only session override of the visitor country used by website pricelists",
    "author": "Armand Polmard",
    "website": "https://arpol.fr",
    "depends": ["website_sale"],
    "data": ["views/templates.xml"],
    "assets": {
        "web.assets_frontend": [
            "website_geoip_country_switcher/static/src/country_switcher.js",
            "website_geoip_country_switcher/static/src/country_switcher.scss",
        ],
    },
    "installable": True,
    "application": False,
    "license": "AGPL-3",
}
