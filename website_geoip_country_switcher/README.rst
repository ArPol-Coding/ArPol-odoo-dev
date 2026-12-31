=====================================
Website GeoIP Country Switcher
=====================================

Developer-only tool to override the GeoIP country used to select website
pricelists.

Usage
=====

Enable developer mode with an internal user. A country selector appears at the
top-right of website pages. Choose a country to store a session-only override,
or *Auto (IP)* to reset it.

The override only changes the result of ``website._get_geoip_country_code()``,
which drives pricelist and eCommerce price selection. The real
``request.geoip`` data is left untouched: visitor statistics, CRM form
defaults, live chat rules and delivery lookups are not altered.

Security
========

Only internal users can call the JSON route. Anonymous and portal users cannot
set an override. No partner, order, country or pricelist record is created or
modified.
