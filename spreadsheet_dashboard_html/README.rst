===============================
Spreadsheet Dashboard HTML Page
===============================

Lets a dashboard of the *Dashboards* application show an HTML page instead of its spreadsheet.
The page is fed by the spreadsheet, so it follows the dashboard filters.

Configuration
=============

#. In *Dashboards > Configuration > Dashboard Pages*, open a dashboard and fill in the
   *HTML Page*. Only the Admin role of the Dashboards application can do it.
#. In the spreadsheet of the dashboard, add a sheet named ``_HTML``. Each row has a name in
   column A and, in column B, the cell or formula that gives its value, for example
   ``=Sales!C12``.
#. In the page, write ``<strong data-cell="name"></strong>`` where the value must appear.

Behaviour
=========

* Page empty: the native display is kept, untouched.
* The filters of the dashboard stay in the bar above the page. Changing one recalculates the
  spreadsheet and updates the values of the page in place.
* Values are shown as the spreadsheet displays them (format included) and always inserted as
  text. A spreadsheet error shows ``#ERROR`` (the message is in the tooltip), an unknown name
  shows ``#NAME?``. The ``data-state`` attribute (``ok``, ``loading``, ``error``, ``missing``)
  lets the page style them.
* A numeric value is also set on the element as the CSS variable ``--cell-value`` (raw
  number). A page can size a bar or a gauge without script, for example
  ``<div data-cell="share" style="width: calc(var(--cell-value) * 1%)"></div>``; scale the
  values to the wanted range in the spreadsheet.
* A *Full screen* button is added to every dashboard. It uses the browser full screen of the
  whole page (so the filter drop-downs stay usable) and hides the menu bar and the dashboard
  list. Where the browser refuses, the same layout is applied without browser full screen and
  *Esc* leaves it.
* The native *Share* link shows the page, frozen with the spreadsheet at the time the link is
  created. Editing the page afterwards does not change an existing link.

Security
========

The page is shown in a sandboxed frame: no script runs and nothing is loaded from outside
(only ``data:`` images). The page is also filtered before display: scripts, frames, forms, event
handlers and external addresses are removed. The page is visible to everyone who can open the
dashboard, as the dashboard itself.

Limitations
===========

* Only single values (``data-cell``). Spreadsheet charts, tables and ranges are not reproduced:
  draw them in the page (HTML, CSS or inline SVG) from values.
* No script in the page.
* Odoo 18 only: the dashboard screen is rewritten in Odoo 19.
