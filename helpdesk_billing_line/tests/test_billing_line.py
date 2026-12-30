from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.helpdesk_timesheet.tests.common import TestHelpdeskTimesheetCommon


@tagged("post_install", "-at_install")
class TestHelpdeskBillingLine(TestHelpdeskTimesheetCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project.allow_billable = True
        cls.helpdesk_team.use_helpdesk_sale_timesheet = True
        cls.hour = cls.env.ref("uom.product_uom_hour")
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
                    (
                        0,
                        0,
                        {
                            "product_id": cls.service.id,
                            "product_uom_qty": 10,
                        },
                    )
                ],
            }
        )
        cls.order.action_confirm()
        cls.sale_line = cls.order.order_line
        cls.contract = cls.env["contract.contract"].create(
            {"name": "Support contract", "partner_id": cls.partner.id}
        )
        cls.formula = cls.env.ref(
            "helpdesk_timesheet_contract.contract_line_qty_formula_helpdesk_timesheet"
        )
        cls.contract_line = cls.env["contract.line"].create(
            {
                "name": "Support",
                "contract_id": cls.contract.id,
                "product_id": cls.service.id,
                "uom_id": cls.hour.id,
                "qty_type": "variable",
                "qty_formula_id": cls.formula.id,
                "date_start": "2026-01-01",
            }
        )

    def _ticket(self, **vals):
        return self.env["helpdesk.ticket"].create(
            {
                "name": "Ticket",
                "team_id": self.helpdesk_team.id,
                "partner_id": self.partner.id,
                **vals,
            }
        )

    def test_setup_proposes_a_sale_line_by_default(self):
        # garde-fou : sans ligne de contrat, Enterprise propose bien la ligne de vente
        self.assertEqual(self._ticket().sale_line_id, self.sale_line)

    def test_choosing_a_contract_line_empties_the_sale_line(self):
        ticket = self._ticket()
        ticket.billing_line = self.contract_line
        self.assertEqual(ticket.contract_line_id, self.contract_line)
        self.assertFalse(ticket.sale_line_id)
        self.assertEqual(ticket.billing_line, self.contract_line)

    def test_choosing_a_sale_line_empties_the_contract_line(self):
        ticket = self._ticket(contract_line_id=self.contract_line.id)
        self.assertFalse(ticket.sale_line_id)
        ticket.billing_line = self.sale_line
        self.assertEqual(ticket.sale_line_id, self.sale_line)
        self.assertFalse(ticket.contract_line_id)
        self.assertEqual(ticket.billing_line, self.sale_line)

    def test_clearing_the_reference_empties_both(self):
        ticket = self._ticket()
        ticket.billing_line = False
        self.assertFalse(ticket.sale_line_id)
        self.assertFalse(ticket.contract_line_id)
        self.assertFalse(ticket.billing_line)

    def test_creation_with_a_contract_line_keeps_the_sale_line_empty(self):
        ticket = self._ticket(contract_line_id=self.contract_line.id)
        self.assertFalse(ticket.sale_line_id)

    def test_writing_a_single_m2o_empties_the_other(self):
        ticket = self._ticket()
        self.assertTrue(ticket.sale_line_id)
        ticket.contract_line_id = self.contract_line
        self.assertFalse(ticket.sale_line_id)
        ticket.sale_line_id = self.sale_line
        self.assertFalse(ticket.contract_line_id)

    def test_both_lines_at_once_are_refused(self):
        ticket = self._ticket()
        with self.assertRaises(ValidationError):
            ticket.write(
                {
                    "sale_line_id": self.sale_line.id,
                    "contract_line_id": self.contract_line.id,
                }
            )
        with self.assertRaises(ValidationError):
            self._ticket(
                sale_line_id=self.sale_line.id,
                contract_line_id=self.contract_line.id,
            )

    def test_enterprise_proposal_does_not_refill_a_contract_ticket(self):
        ticket = self._ticket(contract_line_id=self.contract_line.id)
        # un changement de client relance le calcul de la ligne de vente
        other = self.env["res.partner"].create({"name": "Other"})
        ticket.partner_id = other
        ticket.partner_id = self.partner
        self.assertFalse(ticket.sale_line_id)
        self.assertEqual(ticket.contract_line_id, self.contract_line)

    def test_timesheets_follow_the_chosen_billing_line(self):
        ticket = self._ticket()
        timesheet = self.env["account.analytic.line"].create(
            {
                "name": "Work",
                "project_id": self.project.id,
                "helpdesk_ticket_id": ticket.id,
                "employee_id": self.empl_employee.id,
                "unit_amount": 2,
            }
        )
        self.assertEqual(timesheet.so_line, self.sale_line)
        self.assertFalse(timesheet.contract_line_id)
        ticket.billing_line = self.contract_line
        self.assertFalse(timesheet.so_line)
        self.assertEqual(timesheet.contract_line_id, self.contract_line)
        ticket.billing_line = self.sale_line
        self.assertEqual(timesheet.so_line, self.sale_line)
        self.assertFalse(timesheet.contract_line_id)

    def test_name_search_is_restricted_by_the_ticket_context(self):
        other = self.env["res.partner"].create({"name": "Other customer"})
        other_contract = self.env["contract.contract"].create(
            {"name": "Other contract", "partner_id": other.id}
        )
        other_line = self.contract_line.copy({"contract_id": other_contract.id})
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
        sale_ids = [
            found[0]
            for found in self.env["sale.order.line"]
            .with_context(**context)
            .name_search("")
        ]
        self.assertIn(self.sale_line.id, sale_ids)
        other_order = self.order.copy({"partner_id": other.id})
        other_order.action_confirm()
        sale_ids = [
            found[0]
            for found in self.env["sale.order.line"]
            .with_context(**context)
            .name_search("")
        ]
        self.assertNotIn(other_order.order_line.id, sale_ids)
