# -*- coding: utf-8 -*-
# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "Helpdesk Mgmt Timesheet Contract",
    "version": "18.0.1.0.0",
    "category": "After-Sales",
    "summary": "Link helpdesk tickets and timesheets to a contract line",
    "author": "ArPol",
    "website": "https://arpol.fr",
    "license": "AGPL-3",
    "depends": [
        "helpdesk_mgmt_timesheet",
        "contract_variable_qty_timesheet",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/contract_line_qty_formula_data.xml",
        "views/helpdesk_ticket_views.xml",
        "views/account_analytic_line_views.xml",
        "views/contract_views.xml",
    ],
    "installable": True,
    "application": False,
}
