===============================
Spreadsheet Dashboard HTML Page
===============================

Lets a dashboard of the *Dashboards* application show an HTML page instead of its spreadsheet.
The page is fed by the spreadsheet, so it follows the dashboard filters.

Requirements
============

* The *MCP Server* module (``mcp_server``): the HTML pages are meant to be written by an AI
  assistant through the three tools below. The page can still be typed by hand in
  *Dashboards > Configuration > Dashboard Pages*.
* Odoo Enterprise (``spreadsheet_dashboard_edition``) to change a spreadsheet by commands
  (``dashboard_update`` with ``commands``); creating a dashboard and writing its page work
  without it.

Configuration
=============

#. In *Dashboards > Configuration > Dashboard Pages*, open a dashboard and fill in the
   *HTML Page*. Only the Admin role of the Dashboards application can do it.
#. In the spreadsheet of the dashboard, add a sheet named ``_HTML``. Each row has a name in
   column A and, in column B, the cell or formula that gives its value, for example
   ``=Sales!C12``.
#. In the page, write ``<strong data-cell="name"></strong>`` where the value must appear.
#. For a block of cells (pivot table, extraction, range), create a sheet named ``_HTML_name``
   whose top left cell holds the block, for example ``=Sales!A1:D20`` or a pivot formula, and
   write ``<table data-range="name"></table>`` in the page.

Behaviour
=========

* Page empty: the native display is kept, untouched.
* The filters of the dashboard stay in the bar above the page. Changing one recalculates the
  spreadsheet and updates the values of the page in place.
* Values are shown as the spreadsheet displays them (format included) and always inserted as
  text. A spreadsheet error shows ``#ERROR`` (the message is in the tooltip), an unknown name
  shows ``#NAME?``. The ``data-state`` attribute (``ok``, ``loading``, ``error``, ``missing``)
  lets the page style them.
* A range shows the whole filled area of its ``_HTML_<name>`` sheet, from ``A1`` (empty trailing
  rows and columns are dropped, so a pivot table that grows or shrinks with the filters is
  followed). On a ``<table>``, the ``<tbody>`` is rebuilt and the ``<thead>`` and the styles you
  wrote are kept; ``data-range-header`` makes the first row the header. On any other element a
  table is created inside it. Cells get ``data-type="number"`` and ``--cell-value`` when they
  hold a number, ``data-state`` when they are in error, and the table gets
  ``data-state="missing"`` or ``"empty"`` if the sheet is absent or empty. A range is limited to
  1000 rows and 50 columns (``data-truncated="true"`` is set when it is cut).
* A numeric value is also set on the element as the CSS variable ``--cell-value`` (raw
  number). A page can size a bar or a gauge without script, for example
  ``<div data-cell="share" style="width: calc(var(--cell-value) * 1%)"></div>``; scale the
  values to the wanted range in the spreadsheet.
* A *Full screen* button is added to every dashboard. It uses the browser full screen of the
  whole page (so the filter drop-downs stay usable) and hides the menu bar and the dashboard
  list. Where the browser refuses, the same layout is applied without browser full screen and
  *Esc* leaves it.
* Printing (*Ctrl+P* or the browser menu) prints the whole page, whatever the height of the
  window, without the menu bar, the filter bar and the dashboard list; backgrounds are kept.
  The filter values in use are not printed: show them in the page with a ``data-cell`` bound to
  ``ODOO.FILTER.VALUE("Filter name")``.
* On a narrow screen the page uses the width of the screen: write a responsive page
  (``flex-wrap``, relative widths).
* The native *Share* link shows the page, frozen with the spreadsheet at the time the link is
  created. Editing the page afterwards does not change an existing link.

MCP tools
=========

Three tools are added to the MCP server. They run as the calling user, never with ``sudo``,
and follow the rights of Odoo (Admin role of the Dashboards application to create or modify,
membership of one of the dashboard groups) and the MCP configuration of the model
``spreadsheet.dashboard`` (read, create, write; no deletion, no method call). There is no tool to
delete a dashboard or to create a public link.

``dashboard_read``
    Name, section, allowed groups, visibility, HTML page, spreadsheet snapshot and revisions,
    ``revision_id``, and whether the caller can write.
``dashboard_create``
    Creates a hidden dashboard from a spreadsheet (native JSON) and an optional page. The groups
    are mandatory and the creator must belong to one of them.
``dashboard_update``
    Name, section, groups, visibility (``is_published``), page, and spreadsheet changes as native
    commands added to the history (manual edits are kept; refused if somebody edited the
    spreadsheet since ``revision_id``).

Before writing, the tools check that: the page contains no script, link, form or external
resource; every ``data-cell`` is listed in column A of the ``_HTML`` sheet and its column B is a
formula; every ``data-range`` has its ``_HTML_<name>`` sheet; pivots, lists and filters use
existing models and fields; a command cannot leave the page pointing at something that no longer
exists (a refused command would otherwise make the dashboard fail to open for everybody).

Security
========

The page is shown in a sandboxed frame: no script runs and nothing is loaded from outside
(only ``data:`` images). The page is also filtered before display: scripts, frames, forms, event
handlers and external addresses are removed. The page is visible to everyone who can open the
dashboard, as the dashboard itself.

Limitations
===========

* Spreadsheet charts are not reproduced: draw them in the page (HTML, CSS or inline SVG) from
  values or ranges. Merged cells and cell styles of the spreadsheet are not carried over.
* No script in the page.
* Odoo 18 only: the dashboard screen is rewritten in Odoo 19.
