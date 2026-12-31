from odoo.tests import TransactionCase


class HelpdeskTimesheetContractCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hour = cls.env.ref("uom.product_uom_hour")
        cls.project = cls.env["project.project"].create({"name": "Support"})
        cls.team = cls.env["helpdesk.ticket.team"].create(
            {
                "name": "Support team",
                "allow_timesheet": True,
                "default_project_id": cls.project.id,
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Customer"})
        cls.user_employee = cls.env["res.users"].create(
            {
                "name": "Timesheet user",
                "login": "timesheet_user",
                "email": "timesheet.user@example.com",
                "groups_id": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("hr_timesheet.group_hr_timesheet_user").id,
                            cls.env.ref("helpdesk_mgmt.group_helpdesk_user").id,
                        ],
                    )
                ],
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {"name": "Timesheet employee", "user_id": cls.user_employee.id}
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Support hours",
                "type": "service",
                "uom_id": cls.hour.id,
                "uom_po_id": cls.hour.id,
                "list_price": 80,
            }
        )
        xmlid = "helpdesk_mgmt_timesheet_contract"
        cls.formula = cls.env.ref(
            f"{xmlid}.contract_line_qty_formula_helpdesk_timesheet"
        )
        cls.contract = cls._create_contract(cls.partner)
        cls.contract_line = cls._create_contract_line(cls.contract)
        cls.contract_line_2 = cls._create_contract_line(cls.contract)
        cls.ticket = cls._create_ticket(contract_line_id=cls.contract_line.id)

    @classmethod
    def _create_contract(cls, partner, **vals):
        return cls.env["contract.contract"].create(
            {"name": "Support contract", "partner_id": partner.id, **vals}
        )

    @classmethod
    def _create_contract_line(cls, contract):
        return cls.env["contract.line"].create(
            {
                "name": "Support",
                "contract_id": contract.id,
                "product_id": cls.product.id,
                "uom_id": cls.hour.id,
                "qty_type": "variable",
                "qty_formula_id": cls.formula.id,
                "date_start": "2026-01-01",
                "recurring_rule_type": "monthly",
                "recurring_interval": 1,
            }
        )

    @classmethod
    def _create_ticket(cls, **vals):
        return cls.env["helpdesk.ticket"].create(
            {
                "name": "Ticket",
                "description": "Description",
                "team_id": cls.team.id,
                "partner_id": cls.partner.id,
                "project_id": cls.project.id,
                **vals,
            }
        )

    def _timesheet(self, ticket=None, date="2026-01-10", hours=1.0, **extra):
        ticket = ticket or self.ticket
        return self.env["account.analytic.line"].create(
            {
                "name": "Work",
                "project_id": ticket.project_id.id,
                "ticket_id": ticket.id,
                "employee_id": self.employee.id,
                "date": date,
                "unit_amount": hours,
                **extra,
            }
        )
