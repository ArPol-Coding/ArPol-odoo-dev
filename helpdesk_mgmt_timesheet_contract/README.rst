==================================
Helpdesk Mgmt Timesheet Contract
==================================

Links the tickets of *Helpdesk Management* (OCA) and their timesheets to a contract line of the
*Contracts* application (OCA ``contract``), so that the invoice of the contract bills the time
really spent.

Requirements
============

* OCA/helpdesk ``helpdesk_mgmt_timesheet`` and OCA/contract ``contract_variable_qty_timesheet``.

Configuration
=============

#. On the contract line, set *Quantity type* to *Variable quantity* and choose the formula
   *Helpdesk Timesheets* (*Feuilles de temps du support* in French).
#. Users who set the contract line on tickets need the *Timesheets / User* or the
   *Helpdesk / User* group: they get a read-only access to contracts and contract lines.

Usage
=====

#. On a ticket (customer set, team with timesheets), choose the *Contract Line*. Only the sale
   contracts of the customer, in the company of the ticket, are proposed.
#. The timesheets of the ticket take that line, including those already entered: changing the
   line on the ticket moves them too.
#. A timesheet keeps its own line when it was changed by hand (*Contract Line* column of the
   timesheets of the ticket), when it is validated (Odoo Enterprise *Timesheets*), or when its
   date is already covered by an invoice of the contract line.
#. Invoicing the contract counts, for each period (bounds included), the hours of the timesheets
   attached to the line, converted to the unit of the line. Lines linked to a product (invoice
   lines) are never counted.
#. The contract has a *Timesheets* smart button.

Known issues
============

* No record rule: users who can read contracts see all the contracts of their companies.
* The contract line is not a computed field on purpose: a timesheet must keep its value when the
  ticket changes (manual entry, invoiced period). The propagation is explicit.

Credits
=======

* ArPol (https://arpol.fr)
