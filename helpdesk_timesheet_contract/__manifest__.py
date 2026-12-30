# -*- coding: utf-8 -*-
# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "Helpdesk Timesheet Contract",
    "version": "18.0.1.0.0",
    "category": "Services/Helpdesk",
    "summary": "Link helpdesk tickets and timesheets to a contract line",
    "author": "ArPol",
    "website": "https://arpol.fr",
    "license": "LGPL-3",
    "depends": [
        "helpdesk_timesheet",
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
