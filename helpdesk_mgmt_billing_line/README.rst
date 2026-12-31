===========================
Helpdesk Mgmt Billing Line
===========================

One field on the ticket, *Billing Line*, to choose how the time of the ticket is billed: on a
sales order item (``helpdesk_mgmt_timesheet_sale``) or on a contract line
(``helpdesk_mgmt_timesheet_contract``).

Usage
=====

#. On the ticket, pick a *Sales Order Item* or a *Contract Line* in *Billing Line*. Choosing one
   empties the other; clearing the field makes the ticket non-billable. The list only proposes
   the lines of the customer of the ticket.
#. A ticket and a timesheet are never billed on both lines: saving both is refused.
#. Existing timesheets follow the change, like a new one would: a change of the sales order item
   also recalculates them (``helpdesk_mgmt_timesheet_sale`` does not on its own).
#. Timesheets that must not move are left alone: those already invoiced on a sale, those whose
   sales order item was chosen by hand, those whose contract line was chosen by hand, validated
   or covered by an invoice of the contract. They would otherwise be billed twice.

Known issues
============

* A project that is not billable gives no sales order item to the timesheets (standard
  behaviour); a contract line still works.
* The field is reserved to the *Timesheets / User* group: displaying a sales order item
  requires the right to read sales order lines.

Credits
=======

* ArPol (https://arpol.fr)
