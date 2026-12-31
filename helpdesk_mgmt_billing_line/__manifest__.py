# -*- coding: utf-8 -*-
# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "Helpdesk Mgmt Billing Line",
    "version": "18.0.1.0.0",
    "category": "After-Sales",
    "summary": "One field to bill a ticket on a sales order item or a contract line",
    "author": "ArPol",
    "website": "https://arpol.fr",
    "license": "AGPL-3",
    "depends": [
        "helpdesk_mgmt_timesheet_contract",
        "helpdesk_mgmt_timesheet_sale",
    ],
    "data": [
        "views/helpdesk_ticket_views.xml",
    ],
    "installable": True,
    "application": False,
}
