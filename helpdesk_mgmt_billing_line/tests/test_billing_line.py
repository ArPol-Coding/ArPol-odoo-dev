from odoo.addons.helpdesk_mgmt_timesheet_contract.tests.common import (
    HelpdeskTimesheetContractCommon,
)
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestHelpdeskBillingLine(HelpdeskTimesheetContractCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project.allow_billable = True
        cls.service = cls.env["product.product"].create(
            {
                "name": "Prepaid support",
                "type": "service",
                "service_policy": "ordered_prepaid",
                "uom_id": cls.hour.id,
                "uom_po_id": cls.hour.id,
                "list_price": 80,
            }
        )
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.partner.id,
                "order_line": [
                    (0, 0, {"product_id": cls.service.id, "product_uom_qty": 10}),
                    (0, 0, {"product_id": cls.service.id, "product_uom_qty": 5}),
                ],
            }
        )
        cls.order.action_confirm()
        cls.sale_line, cls.sale_line_2 = cls.order.order_line
        cls.ticket.contract_line_id = False

    def _invoice(self):
        return self.env["account.move"].create(
            {"move_type": "out_invoice", "partner_id": self.partner.id}
        )

    def test_choosing_a_contract_line_empties_the_sale_line(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        ticket.billing_line = self.contract_line
        self.assertEqual(ticket.contract_line_id, self.contract_line)
        self.assertFalse(ticket.sale_line_id)
        self.assertEqual(ticket.billing_line, self.contract_line)

    def test_choosing_a_sale_line_empties_the_contract_line(self):
        ticket = self._create_ticket(contract_line_id=self.contract_line.id)
        self.assertFalse(ticket.sale_line_id)
        ticket.billing_line = self.sale_line
        self.assertEqual(ticket.sale_line_id, self.sale_line)
        self.assertFalse(ticket.contract_line_id)
        self.assertEqual(ticket.billing_line, self.sale_line)

    def test_clearing_the_reference_empties_both(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        ticket.billing_line = False
        self.assertFalse(ticket.sale_line_id)
        self.assertFalse(ticket.contract_line_id)
        self.assertFalse(ticket.billing_line)

    def test_creation_with_one_line_keeps_the_other_empty(self):
        ticket = self._create_ticket(contract_line_id=self.contract_line.id)
        self.assertFalse(ticket.sale_line_id)
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        self.assertFalse(ticket.contract_line_id)

    def test_writing_a_single_m2o_empties_the_other(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        ticket.contract_line_id = self.contract_line
        self.assertFalse(ticket.sale_line_id)
        ticket.sale_line_id = self.sale_line
        self.assertFalse(ticket.contract_line_id)

    def test_both_lines_at_once_are_refused(self):
        ticket = self._create_ticket()
        values = {
            "sale_line_id": self.sale_line.id,
            "contract_line_id": self.contract_line.id,
        }
        with self.assertRaises(ValidationError):
            ticket.write(values)
        with self.assertRaises(ValidationError):
            self._create_ticket(**values)

    def test_project_sale_line_is_not_refilled_on_a_contract_ticket(self):
        self.project.partner_id = self.partner
        self.project.sale_line_id = self.sale_line
        ticket = self._create_ticket(contract_line_id=self.contract_line.id)
        self.assertFalse(ticket.sale_line_id)
        other = self.env["res.partner"].create({"name": "Other"})
        ticket.partner_id = other
        ticket.partner_id = self.partner
        self.project.sale_line_id = self.sale_line_2
        self.assertFalse(ticket.sale_line_id)
        self.assertEqual(ticket.contract_line_id, self.contract_line)

    def test_timesheets_follow_the_chosen_billing_line(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        timesheet = self._timesheet(ticket)
        self.assertEqual(timesheet.so_line, self.sale_line)
        self.assertFalse(timesheet.contract_line_id)
        ticket.billing_line = self.contract_line
        self.assertFalse(timesheet.so_line)
        self.assertEqual(timesheet.contract_line_id, self.contract_line)
        ticket.billing_line = self.sale_line
        self.assertEqual(timesheet.so_line, self.sale_line)
        self.assertFalse(timesheet.contract_line_id)

    def test_changing_the_sale_line_recomputes_existing_timesheets(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        timesheet = self._timesheet(ticket)
        ticket.sale_line_id = self.sale_line_2
        self.assertEqual(timesheet.so_line, self.sale_line_2)
        ticket.sale_line_id = False
        self.assertFalse(timesheet.so_line)

    def test_manual_sale_line_is_protected_in_both_directions(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        timesheet = self._timesheet(ticket)
        timesheet.write({"so_line": self.sale_line_2.id, "is_so_line_edited": True})
        ticket.sale_line_id = self.sale_line
        ticket.billing_line = self.contract_line
        self.assertEqual(timesheet.so_line, self.sale_line_2)
        self.assertFalse(timesheet.contract_line_id)

    def test_timesheet_invoiced_on_a_sale_does_not_move_to_the_contract(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        billed = self._timesheet(ticket)
        free = self._timesheet(ticket)
        billed.timesheet_invoice_id = self._invoice()
        ticket.billing_line = self.contract_line
        self.assertEqual(billed.so_line, self.sale_line)
        self.assertFalse(billed.contract_line_id)
        self.assertFalse(free.so_line)
        self.assertEqual(free.contract_line_id, self.contract_line)

    def test_timesheet_invoiced_on_a_contract_does_not_move_to_the_sale(self):
        ticket = self._create_ticket(contract_line_id=self.contract_line.id)
        old = self._timesheet(ticket, date="2026-01-10")
        recent = self._timesheet(ticket, date="2026-02-10")
        self.contract_line.last_date_invoiced = "2026-01-31"
        ticket.billing_line = self.sale_line
        self.assertEqual(old.contract_line_id, self.contract_line)
        self.assertFalse(old.so_line)
        self.assertFalse(recent.contract_line_id)
        self.assertEqual(recent.so_line, self.sale_line)
        ticket.sale_line_id = self.sale_line_2
        self.assertFalse(old.so_line)
        self.assertEqual(recent.so_line, self.sale_line_2)

    def test_manual_contract_line_stays_out_of_the_sale(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        timesheet = self._timesheet(ticket, contract_line_id=self.contract_line.id)
        self.assertTrue(timesheet.is_contract_line_edited)
        self.assertFalse(timesheet.so_line)

    def test_name_search_is_restricted_by_the_ticket_context(self):
        other = self.env["res.partner"].create({"name": "Other customer"})
        other_line = self.contract_line.copy(
            {"contract_id": self._create_contract(other).id}
        )
        context = {
            "helpdesk_billing_partner_id": self.partner.commercial_partner_id.id,
            "helpdesk_billing_company_id": self.env.company.id,
        }
        ContractLine = self.env["contract.line"].with_context(**context)
        ids = [found[0] for found in ContractLine.name_search("")]
        self.assertIn(self.contract_line.id, ids)
        self.assertNotIn(other_line.id, ids)
        everything = [found[0] for found in self.env["contract.line"].name_search("")]
        self.assertIn(other_line.id, everything)
        SaleLine = self.env["sale.order.line"].with_context(**context)
        self.assertIn(
            self.sale_line.id, [found[0] for found in SaleLine.name_search("")]
        )
        other_order = self.order.copy({"partner_id": other.id})
        other_order.action_confirm()
        self.assertNotIn(
            other_order.order_line[0].id,
            [found[0] for found in SaleLine.name_search("")],
        )

    def test_timesheet_user_chooses_a_contract_line(self):
        ticket = self._create_ticket().with_user(self.user_employee)
        ticket.billing_line = self.contract_line
        self.assertEqual(ticket.contract_line_id, self.contract_line)
        with self.assertRaises(AccessError):
            self.contract_line.with_user(self.user_employee).write({"name": "x"})

    def test_a_timesheet_cannot_have_a_sale_line_and_a_contract_line(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        timesheet = self._timesheet(ticket)
        self.assertEqual(timesheet.so_line, self.sale_line)
        # contrat choisi à la main sur une feuille déjà sur une vente
        with self.assertRaises(ValidationError):
            timesheet.contract_line_id = self.contract_line
        # ligne de vente écrite à la main sur une feuille déjà sur un contrat
        on_contract = self._create_ticket(contract_line_id=self.contract_line.id)
        other = self._timesheet(on_contract)
        with self.assertRaises(ValidationError):
            other.write({"so_line": self.sale_line.id, "is_so_line_edited": True})
        # les deux à la création
        with self.assertRaises(ValidationError):
            self._timesheet(
                self._create_ticket(),
                so_line=self.sale_line.id,
                contract_line_id=self.contract_line.id,
            )

    def test_changing_ticket_billing_never_trips_the_timesheet_constraint(self):
        ticket = self._create_ticket(sale_line_id=self.sale_line.id)
        sheets = self._timesheet(ticket) | self._timesheet(ticket, date="2026-01-12")
        for line in (
            self.contract_line,
            self.sale_line_2,
            self.contract_line,
            self.sale_line,
        ):
            ticket.billing_line = line
            for sheet in sheets:
                self.assertFalse(sheet.so_line and sheet.contract_line_id)
        self.assertEqual(sheets.so_line, self.sale_line)
