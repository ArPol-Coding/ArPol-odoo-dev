from unittest.mock import patch

from odoo import Command, fields
from odoo.addons.mcp_server.controllers import utils as mcp_utils
from odoo.addons.mcp_server.models.mcp_tools_write import McpToolsWrite as OriginalTools
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models.mcp_enabled_model import PARAM_PREFIX

LINE_MODEL = "account.bank.statement.line"
MCP_GROUPS = "base.group_user,mcp_server.group_mcp_user"


class ReconcileToolsCommon(TransactionCase):
    def setUp(self):
        super().setUp()
        # Pas de requête HTTP en test : l'interrupteur général est simulé
        patcher = patch.object(mcp_utils, "is_mcp_enabled", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.env = self.env(context=dict(self.env.context, lang="en_US"))

    def _tools(self, user):
        return self.env["mcp.mixin"].with_user(user).with_context(lang="en_US")


@tagged("post_install", "-at_install")
class TestCallModelMethodUnchanged(ReconcileToolsCommon):
    """Tout autre appel est transmis tel quel à l'outil d'origine."""

    def test_other_calls_are_passed_on(self):
        tools = self.env["mcp.mixin"]
        calls = [
            ("res.partner", "mcp_reconcile", [1], [2], {"move_line_ids": [3]}),
            ("res.partner", "action_archive", [1], None, None),
            (LINE_MODEL, "action_open_recon_st_line", [1], None, None),
            ("account.move", "action_undo_reconciliation", [1], None, None),
            (LINE_MODEL, "_mcp_reconcile", [1], None, {}),
            (LINE_MODEL, None, None, None, None),
        ]
        for model, method, record_ids, args, kwargs in calls:
            with patch.object(
                OriginalTools, "call_model_method", return_value="original"
            ) as original:
                result = tools.call_model_method(
                    model, method, record_ids=record_ids, args=args, kwargs=kwargs
                )
            self.assertEqual(result, "original")
            original.assert_called_once_with(
                model, method, record_ids=record_ids, args=args, kwargs=kwargs
            )

    def test_tool_definition(self):
        tools = self.env["mcp.mixin"]
        meta = tools._get_mcp_tools()["call_model_method"]
        original = OriginalTools.call_model_method._mcp_tool
        for key in ("title", "input_schema", "operation", "annotations"):
            self.assertEqual(meta[key], original[key])
        self.assertTrue(meta["description"].startswith(original["description"]))
        self.assertEqual(
            "mcp_reconcile" in meta["description"], tools._mcp_reconcile_available()
        )
        # Deux lectures donnent le même texte : le cache d'origine n'est pas modifié
        again = tools._get_mcp_tools()["call_model_method"]
        self.assertEqual(again["description"], meta["description"])

    def test_not_available_without_accounting(self):
        tools = self.env["mcp.mixin"]
        with patch.object(type(tools), "_mcp_reconcile_available", return_value=False):
            description = tools._get_mcp_tools()["call_model_method"]["description"]
            self.assertNotIn("mcp_reconcile", description)
            with patch.object(
                OriginalTools, "call_model_method", return_value="original"
            ):
                self.assertEqual(
                    tools.call_model_method(LINE_MODEL, "mcp_reconcile", [1]),
                    "original",
                )

    def test_company_setting(self):
        gates = self.env["mcp.enabled.model"].sudo()
        params = self.env["ir.config_parameter"].sudo()
        key = PARAM_PREFIX + "reconcile_company_ids"
        params.search([("key", "=", key)]).unlink()
        self.env.registry.clear_cache()
        self.assertEqual(gates._mcp_reconcile_company_ids(), ())
        company = self.env["res.company"].create({"name": "MCP setting company"})
        self.env["res.config.settings"].create(
            {"mcp_reconcile_company_ids": [Command.set(company.ids)]}
        ).execute()
        self.assertEqual(gates._mcp_reconcile_company_ids(), (company.id,))
        settings = self.env["res.config.settings"].create({})
        self.assertEqual(settings.mcp_reconcile_company_ids, company)
        settings.mcp_reconcile_company_ids = False
        settings.execute()
        self.assertEqual(gates._mcp_reconcile_company_ids(), ())
        params.set_param(key, "abc, 0x1,, %s " % company.id)
        self.env.registry.clear_cache()
        self.assertEqual(gates._mcp_reconcile_company_ids(), (company.id,))


@tagged("post_install", "-at_install")
class TestReconcile(ReconcileToolsCommon):
    """Rapprochement d'une ligne de relevé avec des factures créées ici."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env["mcp.mixin"]._mcp_reconcile_available():
            cls.skipTest(cls, "Odoo Enterprise accounting is not installed")
        cls.env = cls.env(
            context=dict(cls.env.context, lang="en_US", tracking_disable=True)
        )
        cls.usd = cls.env.ref("base.USD")
        cls.eur = cls.env.ref("base.EUR")
        (cls.usd | cls.eur).active = True
        cls.company = cls._new_company("MCP bank company")
        cls.other_company = cls._new_company("MCP other company")
        cls.env.user.company_ids |= cls.company | cls.other_company
        cls.env = cls.env(
            context=dict(
                cls.env.context,
                allowed_company_ids=[cls.company.id, cls.other_company.id],
            )
        )
        cls.customer = cls.env["res.partner"].create({"name": "MCP customer"})
        cls.contact = cls.env["res.partner"].create(
            {"name": "MCP contact", "parent_id": cls.customer.id}
        )
        cls.stranger = cls.env["res.partner"].create({"name": "MCP stranger"})
        cls.journal = cls._journal(cls.company)

        gates = cls.env["mcp.enabled.model"].sudo()
        gates.with_context(active_test=False).search(
            [("model_name", "in", [LINE_MODEL, "account.move.line"])]
        ).unlink()
        cls.bookkeeper = cls._new_user("bookkeeper", "account.group_account_user")
        cls.not_allowed = cls._new_user("no_method", "account.group_account_user")
        cls.basic = cls._new_user("basic", "account.group_account_basic")
        cls.invoicing = cls._new_user("invoicing", "account.group_account_invoice")
        cls.employee = cls._new_user("employee", "base.group_user")
        cls.rule = gates.create(
            {
                "model_id": cls.env["ir.model"]._get(LINE_MODEL).id,
                "allow_read": True,
                "allow_create": False,
                "allow_write": False,
                "allow_unlink": False,
                "allow_method_calls": True,
                "user_ids": [
                    Command.set(
                        (cls.bookkeeper | cls.basic | cls.invoicing | cls.employee).ids
                    )
                ],
            }
        )
        cls._allow_companies(cls.company)

    @classmethod
    def _new_company(cls, name):
        company = cls.env["res.company"].create(
            {
                "name": name,
                "currency_id": cls.usd.id,
                "country_id": cls.env.ref("base.us").id,
            }
        )
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=company, install_demo=False
        )
        return company

    @classmethod
    def _new_user(cls, login, group):
        companies = cls.company | cls.other_company
        return new_test_user(
            cls.env,
            login="mcp_rec_" + login,
            groups="%s,%s" % (MCP_GROUPS, group),
            company_id=cls.other_company.id,
            company_ids=[Command.set(companies.ids)],
        )

    @classmethod
    def _allow_companies(cls, companies):
        cls.env["ir.config_parameter"].sudo().set_param(
            PARAM_PREFIX + "reconcile_company_ids", ",".join(map(str, companies.ids))
        )
        cls.env.registry.clear_cache()

    @classmethod
    def _journal(cls, company):
        return cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", company.id)], limit=1
        )

    def _invoice(self, amount, move_type="out_invoice", post=True, **vals):
        company = vals.pop("company", self.company)
        invoice = (
            self.env["account.move"]
            .with_company(company)
            .create(
                {
                    "move_type": move_type,
                    "partner_id": self.customer.id,
                    "invoice_date": "2026-01-10",
                    "date": "2026-01-10",
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "name": "Service",
                                "quantity": 1,
                                "price_unit": amount,
                                "tax_ids": [Command.clear()],
                            }
                        )
                    ],
                    **vals,
                }
            )
        )
        if post:
            invoice.action_post()
        return invoice

    def _term(self, invoices):
        return invoices.line_ids.filtered(
            lambda line: line.account_id.account_type
            in ("asset_receivable", "liability_payable")
        )

    def _line(self, amount, journal=None, **vals):
        return self.env[LINE_MODEL].create(
            {
                "journal_id": (journal or self.journal).id,
                "date": "2026-01-20",
                "payment_ref": "Deposit",
                "amount": amount,
                **vals,
            }
        )

    def _call(self, line, amls, user=None, **kwargs):
        return self._tools(user or self.bookkeeper).call_model_method(
            LINE_MODEL,
            "mcp_reconcile",
            record_ids=line.ids,
            kwargs={"move_line_ids": amls.ids, **kwargs},
        )

    def _snapshot(self, line, amls):
        self.env.flush_all()
        self.env.invalidate_all()
        entries = (line.move_id.line_ids | amls).sorted("id")
        return (
            line.is_reconciled,
            [
                (aml.id, aml.account_id.id, aml.balance, aml.amount_residual)
                for aml in entries
            ],
            line.move_id.message_ids.ids,
        )

    def _assert_refused(self, line, amls, message, user=None, error=UserError, **kw):
        before = self._snapshot(line, amls)
        with self.assertRaisesRegex(error, message):
            self._call(line, amls, user=user, **kw)
        self.assertEqual(self._snapshot(line, amls), before)

    # ------------------------------------------------------------------
    # Succès
    # ------------------------------------------------------------------
    def test_one_invoice(self):
        invoice = self._invoice(120.5)
        line = self._line(120.5)
        result = self._call(line, self._term(invoice))["structuredContent"]
        self.assertTrue(result["success"])
        self.assertTrue(result["result"]["reconciled"])
        self.assertEqual(result["result"]["invoices"][0]["id"], invoice.id)
        self.assertEqual(result["result"]["invoices"][0]["amount_residual"], 0)
        self.assertTrue(line.is_reconciled)
        self.assertEqual(invoice.payment_state, "paid")
        self.assertNotIn(
            self.journal.suspense_account_id, line.move_id.line_ids.account_id
        )
        self.assertEqual(line.partner_id, self.customer)
        note = line.move_id.message_ids[0]
        self.assertEqual(note.author_id, self.bookkeeper.partner_id)
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))
        self.assertFalse(note.partner_ids)
        self.assertIn(invoice.name, note.body)
        self.assertIn("120.50", note.body)
        self.assertIn(str(line.id), note.body)

    def test_several_invoices_same_commercial_partner(self):
        invoices = self._invoice(100) | self._invoice(50, partner_id=self.contact.id)
        line = self._line(150, partner_id=self.customer.id)
        self._call(line, self._term(invoices))
        self.assertTrue(line.is_reconciled)
        self.assertEqual(set(invoices.mapped("payment_state")), {"paid"})

    def test_vendor_bill(self):
        bill = self._invoice(80, move_type="in_invoice")
        line = self._line(-80)
        self._call(line, self._term(bill))
        self.assertTrue(line.is_reconciled)
        self.assertEqual(bill.payment_state, "paid")

    def test_invoice_with_payment_without_entry(self):
        invoice = self._invoice(200)
        self.journal.inbound_payment_method_line_ids.payment_account_id = False
        # Comportement du module ``accountant`` : paiement sans écriture comptable
        patcher = patch.object(
            self.env.registry["account.move"],
            "_get_invoice_in_payment_state",
            lambda move: "in_payment",
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        payment = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"journal_id": self.journal.id})
            ._create_payments()
        )
        self.assertFalse(payment.move_id)
        self.assertEqual(payment.state, "in_process")
        self.assertEqual(invoice.amount_residual, 200)
        line = self._line(200)
        self._call(line, self._term(invoice))
        self.assertEqual(invoice.payment_state, "paid")
        self.assertEqual(payment.state, "paid")

    def test_list_sent_as_text(self):
        invoice = self._invoice(10)
        line = self._line(10)
        self._tools(self.bookkeeper).call_model_method(
            LINE_MODEL,
            " mcp_reconcile ",
            record_ids=line.ids,
            kwargs={"move_line_ids": str(self._term(invoice).ids)},
        )
        self.assertTrue(line.is_reconciled)

    def test_undo_then_reconcile_again(self):
        invoice = self._invoice(60)
        line = self._line(60)
        self._call(line, self._term(invoice))
        self._undo(line)
        self.assertFalse(line.is_reconciled)
        self.assertEqual(invoice.amount_residual, 60)
        self._call(line, self._term(invoice))
        self.assertTrue(line.is_reconciled)

    # ------------------------------------------------------------------
    # Droits
    # ------------------------------------------------------------------
    def test_refused_to_non_accountants(self):
        line, amls = self._line(10), self._term(self._invoice(10))
        for user in (self.basic, self.invoicing, self.employee):
            with self.subTest(user=user.login):
                self._assert_refused(
                    line, amls, "Only accountants", user=user, error=AccessError
                )

    def test_refused_without_method_calls(self):
        line, amls = self._line(10), self._term(self._invoice(10))
        self._assert_refused(
            line,
            amls,
            "Method calls are not enabled",
            user=self.not_allowed,
            error=AccessError,
        )

    def test_refused_when_journal_items_are_blocked(self):
        line, amls = self._line(10), self._term(self._invoice(10))
        self.env["mcp.enabled.model"].sudo().create(
            {
                "model_id": self.env["ir.model"]._get("account.move.line").id,
                "no_access": True,
                "allow_read": False,
            }
        )
        self._assert_refused(line, amls, "account.move.line", error=Exception)

    def test_refused_company_not_allowed(self):
        line, amls = self._line(10), self._term(self._invoice(10))
        self._allow_companies(self.other_company)
        self._assert_refused(
            line, amls, "not allowed for the company", error=AccessError
        )
        self._allow_companies(self.env["res.company"])
        self._assert_refused(
            line, amls, "not allowed for the company", error=AccessError
        )

    def test_refused_company_of_another_user(self):
        line, amls = self._line(10), self._term(self._invoice(10))
        self.bookkeeper.company_ids = self.other_company
        self._assert_refused(line, amls, "", error=AccessError)

    # ------------------------------------------------------------------
    # Annulation
    # ------------------------------------------------------------------
    def _undo(self, line, user=None, **kwargs):
        return self._tools(user or self.bookkeeper).call_model_method(
            LINE_MODEL, "action_undo_reconciliation", record_ids=line.ids, **kwargs
        )

    def _reconciled(self, amount=30):
        invoice = self._invoice(amount)
        line = self._line(amount)
        self._call(line, self._term(invoice))
        return line, invoice

    def _assert_undo_refused(self, line, invoice, message, error=AccessError, **kw):
        amls = self._term(invoice)
        before = self._snapshot(line, amls)
        with self.assertRaisesRegex(error, message):
            self._undo(line, **kw)
        self.assertEqual(self._snapshot(line, amls), before)

    def test_undo(self):
        line, invoice = self._reconciled()
        result = self._undo(line)["structuredContent"]
        self.assertTrue(result["success"])
        self.assertFalse(result["result"]["reconciled"])
        self.assertEqual(result["result"]["entries"][0]["id"], invoice.id)
        self.assertEqual(result["result"]["entries"][0]["amount_residual"], 30)
        self.assertFalse(line.is_reconciled)
        self.assertEqual(invoice.amount_residual, 30)
        self.assertIn(
            self.journal.suspense_account_id, line.move_id.line_ids.account_id
        )
        note = line.move_id.message_ids[0]
        self.assertEqual(note.author_id, self.bookkeeper.partner_id)
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))
        self.assertFalse(note.partner_ids)
        self.assertTrue(note.date)
        self.assertIn("undone", note.body)
        self.assertIn(str(line.id), note.body)
        self.assertIn(invoice.name, note.body)

    def test_undo_refused_to_non_accountants(self):
        line, invoice = self._reconciled()
        for user in (self.basic, self.invoicing, self.employee):
            with self.subTest(user=user.login):
                self._assert_undo_refused(line, invoice, "Only accountants", user=user)

    def test_undo_refused_without_method_calls(self):
        line, invoice = self._reconciled()
        self._assert_undo_refused(
            line, invoice, "Method calls are not enabled", user=self.not_allowed
        )

    def test_undo_refused_company_not_allowed(self):
        line, invoice = self._reconciled()
        for companies in (self.other_company, self.env["res.company"]):
            with self.subTest(companies=companies.mapped("name")):
                self._allow_companies(companies)
                self._assert_undo_refused(line, invoice, "not allowed for the company")

    def test_undo_refused_company_of_another_user(self):
        line, invoice = self._reconciled()
        self.bookkeeper.company_ids = self.other_company
        self._assert_undo_refused(line, invoice, "")

    def test_undo_refused_several_lines(self):
        first, __ = self._reconciled()
        second, __ = self._reconciled()
        with self.assertRaisesRegex(UserError, "Only one bank statement line"):
            self._undo(first | second)
        self.assertTrue(first.is_reconciled and second.is_reconciled)

    def test_undo_refused_bad_calls(self):
        line, invoice = self._reconciled()
        self._assert_undo_refused(
            line, invoice, "takes no argument", error=UserError, args=[1]
        )
        self._assert_undo_refused(
            line, invoice, "takes no argument", error=UserError, kwargs={"a": 1}
        )
        for record_ids in (None, [], [True], ["a"], [2**31 - 1]):
            with self.subTest(record_ids=record_ids), self.assertRaises(UserError):
                self._tools(self.bookkeeper).call_model_method(
                    LINE_MODEL, " action_undo_reconciliation ", record_ids=record_ids
                )
        self.assertTrue(line.is_reconciled)

    def test_undo_refused_not_reconciled(self):
        invoice = self._invoice(30)
        self._assert_undo_refused(
            self._line(30), invoice, "is not reconciled", error=UserError
        )

    def test_undo_nothing_written_when_the_log_fails(self):
        line, invoice = self._reconciled()
        with patch.object(
            type(self.env["mcp.mixin"]),
            "_mcp_undo_reconcile_log",
            side_effect=UserError("no log"),
        ):
            self._assert_undo_refused(line, invoice, "no log", error=UserError)

    # ------------------------------------------------------------------
    # Refus : appel
    # ------------------------------------------------------------------
    def test_refused_several_lines(self):
        amls = self._term(self._invoice(10))
        lines = self._line(10) | self._line(10)
        with self.assertRaisesRegex(UserError, "Only one bank statement line"):
            self._call(lines, amls)
        self.assertFalse(any(line.is_reconciled for line in lines))

    def test_refused_bad_arguments(self):
        line, amls = self._line(10), self._term(self._invoice(10))
        tools = self._tools(self.bookkeeper)
        bad_calls = [
            {"record_ids": None, "kwargs": {"move_line_ids": amls.ids}},
            {"record_ids": [], "kwargs": {"move_line_ids": amls.ids}},
            {"record_ids": [True], "kwargs": {"move_line_ids": amls.ids}},
            {"record_ids": line.ids},
            {"record_ids": line.ids, "kwargs": []},
            {"record_ids": line.ids, "kwargs": "x"},
            {"record_ids": line.ids, "kwargs": {"move_line_ids": []}},
            {"record_ids": line.ids, "kwargs": {"move_line_ids": ["a"]}},
            {"record_ids": line.ids, "kwargs": {"move_line_ids": amls.ids * 2}},
            {"record_ids": line.ids, "kwargs": {"move_line_ids": [2**31 - 1]}},
            {"record_ids": [2**31 - 1], "kwargs": {"move_line_ids": amls.ids}},
            {"record_ids": line.ids, "args": [amls.ids]},
            {
                "record_ids": line.ids,
                "kwargs": {"move_line_ids": amls.ids, "allow_partial": True},
            },
        ]
        for call in bad_calls:
            with self.subTest(call=call), self.assertRaises(UserError):
                tools.call_model_method(LINE_MODEL, "mcp_reconcile", **call)
        self.assertFalse(line.is_reconciled)

    # ------------------------------------------------------------------
    # Refus : ligne et factures
    # ------------------------------------------------------------------
    def test_refused_already_reconciled(self):
        line = self._line(10)
        self._call(line, self._term(self._invoice(10)))
        self._assert_refused(line, self._term(self._invoice(10)), "already reconciled")

    def test_refused_line_not_posted(self):
        line = self._line(10)
        line.move_id.button_draft()
        self._assert_refused(line, self._term(self._invoice(10)), "not posted")

    def test_refused_line_with_foreign_currency(self):
        line = self._line(10, foreign_currency_id=self.eur.id, amount_currency=9)
        self._assert_refused(line, self._term(self._invoice(10)), "foreign currency")

    def test_refused_draft_invoice(self):
        invoice = self._invoice(10, post=False)
        self._assert_refused(self._line(10), self._term(invoice), "not posted")

    def test_refused_paid_invoice(self):
        invoice = self._invoice(10)
        self._call(self._line(10), self._term(invoice))
        self._assert_refused(self._line(10), self._term(invoice), "already paid")

    def test_refused_other_company_invoice(self):
        invoice = self._invoice(10, company=self.other_company)
        self._assert_refused(self._line(10), self._term(invoice), "company of the bank")

    def test_refused_not_a_receivable_line(self):
        invoice = self._invoice(10)
        income = invoice.line_ids - self._term(invoice)
        self._assert_refused(self._line(10), income, "receivable or payable")

    def test_refused_not_an_invoice(self):
        accounts = self._term(self._invoice(10)).account_id | self.env[
            "account.account"
        ].search(
            [
                ("company_ids", "in", self.company.ids),
                ("account_type", "=", "income"),
            ],
            limit=1,
        )
        entry = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": fields.Date.to_date("2026-01-10"),
                "line_ids": [
                    Command.create(
                        {
                            "account_id": account.id,
                            "partner_id": self.customer.id,
                            "balance": balance,
                        }
                    )
                    for account, balance in zip(accounts, (10, -10))
                ],
            }
        )
        entry.action_post()
        self._assert_refused(self._line(10), self._term(entry), "receivable or payable")

    def test_refused_wrong_direction(self):
        invoice = self._invoice(10)
        self._assert_refused(self._line(-10), self._term(invoice), "direction")

    def test_refused_different_partners(self):
        invoices = self._invoice(10) | self._invoice(5, partner_id=self.stranger.id)
        self._assert_refused(self._line(15), self._term(invoices), "same partner")

    def test_refused_partner_of_the_line(self):
        line = self._line(10, partner_id=self.stranger.id)
        self._assert_refused(line, self._term(self._invoice(10)), "not the partner")

    def test_refused_other_currency(self):
        invoice = self._invoice(10, currency_id=self.eur.id)
        self._assert_refused(self._line(10), self._term(invoice), "currency")

    def test_refused_amount_not_equal(self):
        amls = self._term(self._invoice(10))
        for amount in (9.99, 10.01, 5, 20):
            with self.subTest(amount=amount):
                self._assert_refused(self._line(amount), amls, "not equal")

    def test_refused_when_odoo_adds_a_discount(self):
        term = self.env["account.payment.term"].create(
            {
                "name": "MCP early discount",
                "company_id": self.company.id,
                "early_discount": True,
                "discount_percentage": 10,
                "discount_days": 30,
                "line_ids": [
                    Command.create(
                        {"value": "percent", "value_amount": 100, "nb_days": 60}
                    )
                ],
            }
        )
        invoice = self._invoice(100, invoice_payment_term_id=term.id)
        self._assert_refused(self._line(90), self._term(invoice), "not equal")

    def test_refused_when_native_result_is_not_exact(self):
        """Filet de sécurité : tout ce que la méthode native ajouterait est refusé."""
        line, amls = self._line(10), self._term(self._invoice(10))
        with patch.object(
            type(self.env["mcp.mixin"]),
            "_mcp_reconcile_check_amount",
            lambda *args: None,
        ):
            for amount in (4, 30):
                with self.subTest(amount=amount):
                    self._assert_refused(
                        line, self._term(self._invoice(amount)), "add a difference"
                    )
        self._call(line, amls)

    def test_nothing_written_when_the_log_fails(self):
        line, amls = self._line(10), self._term(self._invoice(10))
        with patch.object(
            type(self.env["mcp.mixin"]),
            "_mcp_reconcile_log",
            side_effect=UserError("no log"),
        ):
            self._assert_refused(line, amls, "no log")
