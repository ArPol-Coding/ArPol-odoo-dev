# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Spreadsheet Dashboard HTML Page",
    "version": "18.0.1.2.0",
    "category": "Productivity/Dashboard",
    "summary": "Replace the display of a dashboard by an HTML page fed by its spreadsheet, with MCP tools to build it",
    "author": "Armand Polmard",
    "website": "https://arpol.fr",
    "depends": ["spreadsheet_dashboard", "mcp_server"],
    "data": [
        "views/spreadsheet_dashboard_views.xml",
    ],
    "assets": {
        "spreadsheet.o_spreadsheet": [
            "spreadsheet_dashboard_html/static/src/shared/**/*.js",
            "spreadsheet_dashboard_html/static/src/shared/**/*.xml",
            "spreadsheet_dashboard_html/static/src/backend/**/*.js",
            "spreadsheet_dashboard_html/static/src/backend/**/*.xml",
        ],
        "spreadsheet.public_spreadsheet": [
            "spreadsheet_dashboard_html/static/src/shared/**/*.js",
            "spreadsheet_dashboard_html/static/src/shared/**/*.xml",
            "spreadsheet_dashboard_html/static/src/public/**/*.js",
            "spreadsheet_dashboard_html/static/src/public/**/*.xml",
            "spreadsheet_dashboard_html/static/src/public/**/*.scss",
        ],
        "web.assets_backend": [
            "spreadsheet_dashboard_html/static/src/backend/**/*.scss",
        ],
        "web.assets_unit_tests": [
            "spreadsheet_dashboard_html/static/tests/**/*",
        ],
    },
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
