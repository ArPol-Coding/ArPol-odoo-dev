from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import HelpdeskTimesheetContractCommon


@tagged("post_install", "-at_install")
class TestHelpdeskTimesheetContract(HelpdeskTimesheetContractCommon):
    def test_fields_are_stored_and_indexed(self):
        for model in ("account.analytic.line", "helpdesk.ticket"):
            field = self.env[model]._fields["contract_line_id"]
            self.assertTrue(field.store, model)
            self.assertTrue(field.index, model)
        self.assertFalse(
            self.env["account.analytic.line"]._fields["contract_line_id"].compute
        )

    def test_new_timesheet_inherits_ticket_line(self):
        timesheet = self._timesheet()
        self.assertEqual(timesheet.contract_line_id, self.contract_line)
        self.assertEqual(timesheet.contract_id, self.contract)
        self.assertFalse(timesheet.is_contract_line_edited)

    def test_timesheet_created_from_the_ticket_form_inherits_the_line(self):
        timesheet = (
            self.env["account.analytic.line"]
            .with_context(default_ticket_id=self.ticket.id)
            .create(
                {
                    "name": "Work",
                    "project_id": self.project.id,
                    "employee_id": self.employee.id,
                    "unit_amount": 1,
                }
            )
        )
        self.assertEqual(timesheet.ticket_id, self.ticket)
        self.assertEqual(timesheet.contract_line_id, self.contract_line)

    def test_timesheet_without_ticket_line_stays_empty(self):
        ticket = self._create_ticket()
        timesheet = self._timesheet(ticket)
        self.assertFalse(timesheet.contract_line_id)

    def test_ticket_change_updates_unedited_timesheets(self):
        timesheet = self._timesheet()
        self.ticket.contract_line_id = self.contract_line_2
        self.assertEqual(timesheet.contract_line_id, self.contract_line_2)
        self.ticket.contract_line_id = False
        self.assertFalse(timesheet.contract_line_id)

    def test_manual_line_is_protected(self):
        timesheet = self._timesheet()
        timesheet.contract_line_id = self.contract_line_2
        self.assertTrue(timesheet.is_contract_line_edited)
        self.ticket.contract_line_id = False
        self.assertEqual(timesheet.contract_line_id, self.contract_line_2)

    def test_explicit_line_at_creation_is_protected(self):
        timesheet = self._timesheet(contract_line_id=self.contract_line_2.id)
        self.assertEqual(timesheet.contract_line_id, self.contract_line_2)
        self.assertTrue(timesheet.is_contract_line_edited)
        same = self._timesheet(contract_line_id=self.contract_line.id)
        self.assertFalse(same.is_contract_line_edited)

    def test_matching_the_ticket_again_resumes_following(self):
        timesheet = self._timesheet()
        timesheet.contract_line_id = self.contract_line_2
        timesheet.contract_line_id = self.contract_line
        self.assertFalse(timesheet.is_contract_line_edited)
        self.ticket.contract_line_id = self.contract_line_2
        self.assertEqual(timesheet.contract_line_id, self.contract_line_2)

    def test_moving_a_timesheet_to_another_ticket_follows_the_new_ticket(self):
        other = self._create_ticket(contract_line_id=self.contract_line_2.id)
        timesheet = self._timesheet()
        timesheet.ticket_id = other
        self.assertEqual(timesheet.contract_line_id, self.contract_line_2)
        manual = self._timesheet()
        manual.contract_line_id = False
        self.assertTrue(manual.is_contract_line_edited)
        manual.ticket_id = other
        self.assertFalse(manual.contract_line_id)

    def test_invoiced_period_is_locked(self):
        old = self._timesheet(date="2026-01-10")
        recent = self._timesheet(date="2026-02-10")
        self.contract_line.last_date_invoiced = "2026-01-31"
        self.ticket.contract_line_id = self.contract_line_2
        self.assertEqual(old.contract_line_id, self.contract_line)
        self.assertEqual(recent.contract_line_id, self.contract_line_2)

    def test_validated_timesheet_is_locked(self):
        if "validated" not in self.env["account.analytic.line"]._fields:
            self.skipTest("timesheet_grid is not installed")
        timesheet = self._timesheet()
        timesheet.validated = True
        self.ticket.contract_line_id = self.contract_line_2
        self.assertEqual(timesheet.contract_line_id, self.contract_line)

    def test_quantity_counts_period_bounds_and_filters(self):
        self._timesheet(date="2025-12-31", hours=5)
        self._timesheet(date="2026-01-01", hours=1)
        self._timesheet(date="2026-01-31", hours=2)
        self._timesheet(date="2026-02-01", hours=7)
        other_line = self._timesheet(date="2026-01-15", hours=11)
        other_line.contract_line_id = self.contract_line_2
        product_line = self._timesheet(date="2026-01-15", hours=13)
        product_line.product_id = self.product
        quantity = self.contract_line._get_helpdesk_timesheet_quantity(
            "2026-01-01", "2026-01-31"
        )
        self.assertAlmostEqual(quantity, 3.0)

    def test_quantity_converts_to_the_unit_of_the_line(self):
        day = self.env.ref("uom.product_uom_day")
        self._timesheet(hours=2, product_uom_id=day.id)
        self._timesheet(hours=1, product_uom_id=self.hour.id)
        expected = day._compute_quantity(2, self.hour, round=False) + 1
        quantity = self.contract_line._get_helpdesk_timesheet_quantity(
            "2026-01-01", "2026-01-31"
        )
        self.assertAlmostEqual(quantity, expected)

    def test_invoice_uses_the_formula(self):
        self._timesheet(date="2026-01-05", hours=2)
        self._timesheet(date="2026-01-20", hours=1.5)
        self._timesheet(date="2026-02-02", hours=9)
        self.contract_line_2.write({"qty_type": "fixed", "quantity": 0})
        invoice = self.contract._recurring_create_invoice()
        lines = invoice.invoice_line_ids.filtered(
            lambda line: line.contract_line_id == self.contract_line
        )
        self.assertAlmostEqual(lines.quantity, 3.5)

    def test_formula_accepts_an_empty_line(self):
        # la contrainte du modèle de formule évalue le code sur une ligne vide
        self.assertTrue(self.formula.exists())
        self.assertTrue(self.formula.code)

    def test_domain_restricts_to_the_customer_sale_contracts(self):
        other_partner = self.env["res.partner"].create({"name": "Other"})
        other_line = self._create_contract_line(self._create_contract(other_partner))
        domain = [
            ("contract_id.contract_type", "=", "sale"),
            ("contract_id.company_id", "=", self.ticket.company_id.id),
            ("partner_id", "child_of", self.ticket.commercial_partner_id.id),
        ]
        found = self.env["contract.line"].search(domain)
        self.assertIn(self.contract_line, found)
        self.assertNotIn(other_line, found)

    def test_purchase_contract_is_refused(self):
        purchase = self._create_contract(self.partner, contract_type="purchase")
        line = self._create_contract_line(purchase)
        with self.assertRaises(ValidationError):
            self.ticket.contract_line_id = line

    def test_contract_of_another_company_is_refused(self):
        company = self.env["res.company"].create({"name": "Other company"})
        contract = self._create_contract(self.partner, company_id=company.id)
        line = self._create_contract_line(contract)
        with self.assertRaises(ValidationError):
            self.ticket.contract_line_id = line

    def test_partner_change_clears_a_foreign_line(self):
        other_partner = self.env["res.partner"].create({"name": "Other"})
        self.ticket.partner_id = other_partner
        self.ticket._onchange_partner_id_contract_line()
        self.assertFalse(self.ticket.contract_line_id)

    def test_timesheet_user_reads_but_never_writes_contracts(self):
        line = self.contract_line.with_user(self.user_employee)
        self.assertTrue(line.read(["name", "contract_id"]))
        self.assertTrue(self.contract.with_user(self.user_employee).read(["name"]))
        with self.assertRaises(AccessError):
            line.write({"name": "Hacked"})
        with self.assertRaises(AccessError):
            self.contract.with_user(self.user_employee).write({"name": "Hacked"})
        with self.assertRaises(AccessError):
            self.env["contract.line"].with_user(self.user_employee).create(
                {"name": "x", "contract_id": self.contract.id}
            )

    def test_timesheet_user_links_a_line_to_a_ticket(self):
        ticket = self.ticket.with_user(self.user_employee)
        ticket.contract_line_id = self.contract_line_2
        self.assertEqual(self.ticket.contract_line_id, self.contract_line_2)

    def test_timesheet_user_timesheets_of_others_are_updated(self):
        other_user = self.env["res.users"].create(
            {
                "name": "Other",
                "login": "other_timesheet_user",
                "groups_id": [
                    (6, 0, [self.env.ref("hr_timesheet.group_hr_timesheet_user").id])
                ],
            }
        )
        other_employee = self.env["hr.employee"].create(
            {"name": "Other employee", "user_id": other_user.id}
        )
        timesheet = self._timesheet(employee_id=other_employee.id)
        self.ticket.with_user(self.user_employee).contract_line_id = (
            self.contract_line_2
        )
        self.assertEqual(timesheet.contract_line_id, self.contract_line_2)

    def test_contract_timesheet_button(self):
        self._timesheet()
        self.contract.invalidate_recordset()
        self.assertEqual(self.contract.timesheet_count, 1)
        action = self.contract.action_view_timesheets()
        self.assertEqual(action["domain"], [("contract_id", "=", self.contract.id)])
