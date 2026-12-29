import json

from lxml import html

from odoo import Command
from odoo.tests import HttpCase, tagged

from .common import FormulaCase

PIXEL = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="


@tagged("post_install", "-at_install")
class TestFormulaRoutes(FormulaCase, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_formula_data()
        cls.website.user_id.partner_id.property_product_pricelist = cls.pricelist

    def _render(self, products):
        response = self.url_open(
            "/shop/formulas/render",
            data=json.dumps({"params": {"products": products}}),
            headers={"Content-Type": "application/json"},
        )
        payload = response.json()
        self.assertNotIn("error", payload)
        return payload["result"]

    def _cards(self, result):
        return html.fromstring(result["html"]).xpath("//*[@data-min-qty]")

    def test_render_five_cards(self):
        cards = self._cards(self._render(self._entries(self.product_a, self.box)))
        self.assertEqual([card.get("data-min-qty") for card in cards], ["1", "8", "15", "1", "2"])
        for card in cards:
            [form] = card.xpath(".//form[@action='/shop/cart/update']")
            self.assertTrue(form.xpath(".//input[@name='csrf_token']/@value")[0])
        self.assertEqual(
            cards[3].xpath(".//input[@name='product_id']/@value"),
            [str(self.box.product_variant_id.id)],
        )

    def test_all_skipped_returns_empty_html(self):
        self.assertEqual(self._render(self._entries(self.zero))["html"], "")
        self.assertEqual(self._render([])["html"], "")

    def test_malformed_products_ignored(self):
        self.assertEqual(self._render("nope")["html"], "")
        self.assertEqual(self._render([{"id": "x"}, 3, None])["html"], "")

    def test_skipped_hidden_from_public(self):
        entries = self._entries(self.product_a, self.zero)
        self.assertEqual(self._render(entries)["skipped"], [])
        self.authenticate("admin", "admin")
        self.env.ref("base.user_admin").partner_id.property_product_pricelist = self.pricelist
        self.assertEqual(
            [s["product_tmpl_id"] for s in self._render(entries)["skipped"]], [self.zero.id]
        )

    def test_image_access(self):
        self.line_a8.formula_image = PIXEL
        self.assertEqual(self.url_open(f"/shop/formulas/image/{self.line_a8.id}").status_code, 200)
        other = self._create_pricelist("Private", self.chf)
        other.website_id = self.env["website"].create({"name": "Other"})
        hidden = self._create_line(self.product_a, 1, 1.0, pricelist=other, formula_image=PIXEL)
        self.assertEqual(self.url_open(f"/shop/formulas/image/{hidden.id}").status_code, 404)
        self.product_a.is_published = False
        self.assertEqual(self.url_open(f"/shop/formulas/image/{self.line_a8.id}").status_code, 404)

    def _add_to_cart(self, card, quantity):
        fields = {i.get("name"): i.get("value") for i in card.xpath(".//form//input")}
        fields["add_qty"] = quantity
        before = self.env["sale.order"].search([], order="id desc", limit=1).id or 0
        self.url_open("/shop/cart/update", data=fields)
        return self.env["sale.order"].search([("id", ">", before)])

    def test_cart_matches_preview(self):
        cards = self._cards(self._render(self._entries(self.product_a, self.box)))
        order = self._add_to_cart(cards[2], 15)
        self.assertEqual(order.pricelist_id, self.pricelist)
        self.assertEqual(order.amount_untaxed, 448.50)
        self._add_to_cart(cards[4], 2)
        self.assertEqual(
            order.order_line.filtered(
                lambda line: line.product_id == self.box.product_variant_id
            ).price_subtotal,
            1760.00,
        )

    def test_cart_matches_preview_tax_included(self):
        tax = self.env["account.tax"].create({
            "name": "Formula 8.1%", "amount": 8.1, "amount_type": "percent",
        })
        self.product_a.taxes_id = [Command.set(tax.ids)]
        self.website.show_line_subtotals_tax_selection = "tax_included"
        card = self._cards(self._render(self._entries(self.product_a)))[1]
        order = self._add_to_cart(card, 8)
        self.assertEqual(order.amount_total, float(card.get("data-total")))

    def test_cart_matches_fallback_converted(self):
        # Fiche en CHF, liste en USD, taux non rond : la conversion a vraiment lieu.
        self.env.company.currency_id = self.chf
        self.env["product.template"].invalidate_model(["currency_id"])
        self.env["res.currency.rate"].search([("currency_id", "=", self.usd.id)]).unlink()
        self.env["res.currency.rate"].create({
            "currency_id": self.usd.id, "company_id": self.env.company.id,
            "name": "2020-01-01", "rate": 1.1767336,
        })
        pricelist = self._create_pricelist("Formulas USD", self.usd)
        self._create_line(self.product_a, 36, 35.0, pricelist=pricelist)
        self.pricelist.active = False
        self.website.user_id.partner_id.property_product_pricelist = pricelist
        [card] = self._cards(self._render(self._entries(self.product_a)))
        order = self._add_to_cart(card, 8)
        self.assertEqual(order.currency_id, self.usd)
        unit_price = json.loads(card.get("data-tiers"))[0][1]
        self.assertEqual(order.amount_untaxed, self.usd.round(8 * unit_price))
        self.assertEqual(order.amount_untaxed, 375.61)

    def test_cart_matches_percentage_rule(self):
        self._create_line(
            self.empty_1, 8, 0, compute_price="percentage", percent_price=15
        )
        self.empty_1.list_price = 39.90
        [card] = self._cards(self._render(self._entries(self.empty_1)))
        order = self._add_to_cart(card, 8)
        self.assertEqual(order.amount_untaxed, 271.32)
        self.assertEqual(float(card.get("data-total")), 271.32)

    def test_cards_translated(self):
        self.env["res.lang"]._activate_lang("fr_FR")
        self.env["ir.module.module"].search(
            [("name", "=", "website_sale_pricelist_formula")]
        )._update_translations(["fr_FR"])
        self.website.language_ids += self.env.ref("base.lang_fr")
        self.line_a1.with_context(lang="fr_FR").formula_name = "Unité"
        self.opener.cookies["frontend_lang"] = "fr_FR"
        result = self._render(self._entries(self.product_a))["html"]
        for text in ("Unité", "Ajouter au panier", "Vous économisez", "Le plus choisi"):
            self.assertIn(text, result)

    def _min_labels(self):
        cards = self._cards(self._render(self._entries(self.product_a)))
        return [
            " ".join(card.xpath(".//*[hasclass('s_pricelist_formula_min')]")[0]
                     .text_content().split())
            for card in cards
        ]

    def test_min_label(self):
        self.assertEqual(self._min_labels(), ["Min. 1 Unit", "Min. 8 Units", "Min. 15 Units"])

    def test_min_label_translated(self):
        self.env["res.lang"]._activate_lang("fr_FR")
        self.env["ir.module.module"].search(
            [("name", "in", ["uom", "website_sale_pricelist_formula"])]
        )._update_translations(["fr_FR"])
        self.website.language_ids += self.env.ref("base.lang_fr")
        # Le pluriel est le nom de l'unité ; la traduction d'Odoo (« Unité(s) ») est remplacée.
        self.env.ref("uom.product_uom_unit").with_context(lang="fr_FR").name = "Unités"
        self.opener.cookies["frontend_lang"] = "fr_FR"
        self.assertEqual(self._min_labels(), ["Min. 1 Unité", "Min. 8 Unités", "Min. 15 Unités"])
