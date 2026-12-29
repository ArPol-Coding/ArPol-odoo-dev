from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged

from .common import FormulaCase


@tagged("post_install", "-at_install")
class TestFormulaCards(FormulaCase, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Société en CHF : list_price est alors comparable à la liste sans conversion.
        cls.env.ref("base.CHF").active = True
        cls.env.company.currency_id = cls.env.ref("base.CHF")
        cls._setup_formula_data()

    def _block(self, *products, pricelist=None):
        return self.website._get_formula_block(
            self._entries(*products), pricelist or self.pricelist
        )

    def _shape(self, block):
        return [(card["product_tmpl_id"], card["min_qty"]) for card in block["cards"]]

    def test_formula_fields_translatable(self):
        self.env["res.lang"]._activate_lang("fr_FR")
        line = self.line_a1
        line.with_context(lang="en_US").formula_name = "Unit"
        line.with_context(lang="fr_FR").formula_name = "Unité"
        line.with_context(lang="en_US").formula_description = "One piece"
        line.with_context(lang="fr_FR").formula_description = "Une pièce"
        self.assertEqual(line.with_context(lang="en_US").formula_name, "Unit")
        self.assertEqual(line.with_context(lang="fr_FR").formula_name, "Unité")
        self.assertEqual(line.with_context(lang="en_US").formula_description, "One piece")
        self.assertEqual(line.with_context(lang="fr_FR").formula_description, "Une pièce")

    def test_five_cards_in_sequence(self):
        a, box = self.product_a.id, self.box.id
        block = self._block(self.product_a, self.box)
        self.assertEqual(self._shape(block), [(a, 1), (a, 8), (a, 15), (box, 1), (box, 2)])
        self.assertEqual(
            [card["name"] for card in block["cards"]], ["Unit", "Start", "Practice", "", ""]
        )
        self.assertEqual(
            [card["highlight"] for card in block["cards"]], [False, False, True, False, False]
        )

    def test_reversed_sequence(self):
        a, box = self.product_a.id, self.box.id
        expected = [(box, 1), (box, 2), (a, 1), (a, 8), (a, 15)]
        self.assertEqual(self._shape(self._block(self.box, self.product_a)), expected)
        # C'est la séquence qui compte, pas la position dans la liste reçue.
        entries = [{"id": a, "sequence": 2}, {"id": box, "sequence": 1}]
        block = self.website._get_formula_block(entries, self.pricelist)
        self.assertEqual(self._shape(block), expected)

    def test_no_line_first_middle_last(self):
        block = self._block(self.empty_1, self.product_a, self.empty_2, self.box, self.empty_3)
        a, box = self.product_a.id, self.box.id
        self.assertEqual(self._shape(block), [
            (self.empty_1.id, 1),
            (a, 1), (a, 8), (a, 15),
            (self.empty_2.id, 1),
            (box, 1), (box, 2),
            (self.empty_3.id, 1),
        ])
        self.assertFalse(block["skipped"])
        for card in (block["cards"][0], block["cards"][4], block["cards"][7]):
            self.assertFalse(card["item_id"])
            self.assertEqual(card["unit_price"], 10.0)
            self.assertEqual(card["default_qty"], 1)
            self.assertEqual(card["saving"], 0)
        self.assertEqual(block["cards"][0]["name"], "Empty 1")

    def test_expired_line_falls_back(self):
        yesterday = fields.Datetime.now() - timedelta(days=1)
        self._create_line(self.empty_1, 1, 5.0, date_end=yesterday)
        [card] = self._block(self.empty_1)["cards"]
        self.assertFalse(card["item_id"])
        self.assertEqual(card["unit_price"], 10.0)

    def test_global_rule_applies_to_fallback(self):
        self.env["product.pricelist.item"].create({
            "pricelist_id": self.pricelist.id,
            "applied_on": "3_global",
            "compute_price": "percentage",
            "percent_price": 10,
        })
        [card] = self._block(self.empty_1)["cards"]
        self.assertFalse(card["item_id"])
        self.assertEqual(card["unit_price"], 9.0)

    def test_zero_line_gives_no_card(self):
        block = self._block(self.product_a, self.zero, self.box)
        self.assertEqual(len(block["cards"]), 5)
        self.assertEqual([s["product_tmpl_id"] for s in block["skipped"]], [self.zero.id])

    def test_zero_tier_among_others(self):
        self._create_line(self.empty_1, 1, 0.0)
        self._create_line(self.empty_1, 8, 9.0)
        [card] = self._block(self.empty_1)["cards"]
        self.assertEqual(card["min_qty"], 8)
        self.assertEqual(card["tiers"], [[1, 0.0], [8, 9.0]])

    def test_first_line_above_one(self):
        self._create_line(self.empty_1, 8, 9.0)
        [card] = self._block(self.empty_1)["cards"]
        self.assertEqual(card["min_qty"], 8)
        self.assertEqual(card["tiers"], [[1, 10.0], [8, 9.0]])

    def test_duplicate_quantity(self):
        self._create_line(self.product_a, 8, 32.0)
        cards = self._block(self.product_a)["cards"]
        self.assertEqual([card["min_qty"] for card in cards], [1, 8, 15])
        applied = self.pricelist._get_product_price(self.product_a.product_variant_id, 8)
        self.assertEqual(cards[1]["unit_price"], applied)

    def test_saving(self):
        cards = self._block(self.product_a, self.box)["cards"]
        self.assertEqual(
            [(card["total"], card["saving"]) for card in cards],
            [(39.90, 0), (271.20, 48.00), (448.50, 150.00), (896.40, 540.00), (1760.00, 1112.80)],
        )

    def test_price_above_list_price(self):
        self._create_line(self.empty_1, 1, 45.0)
        [card] = self._block(self.empty_1)["cards"]
        self.assertEqual(card["saving"], 0)

    def test_converted_currency(self):
        self.env["res.currency.rate"].search([("currency_id", "=", self.usd.id)]).unlink()
        self.env["res.currency.rate"].create({
            "currency_id": self.usd.id,
            "company_id": self.env.company.id,
            "name": "2020-01-01",
            "rate": 1.25,
        })
        pricelist = self._create_pricelist("Formulas USD", self.usd)
        self._create_line(self.product_a, 36, 35.0, pricelist=pricelist)
        [card] = self._block(self.product_a, pricelist=pricelist)["cards"]
        self.assertEqual(card["reference_price"], 49.875)
        self.assertEqual(card["total"], 1260.0)
        self.assertEqual(card["saving"], 535.5)

    def test_tax_included_display(self):
        tax = self.env["account.tax"].create({
            "name": "Formula 8.1%", "amount": 8.1, "amount_type": "percent",
        })
        self.product_a.taxes_id = [Command.set(tax.ids)]
        self.website.show_line_subtotals_tax_selection = "tax_included"
        cards = self._block(self.product_a)["cards"]
        self.assertEqual(cards[1]["total"], 293.17)
        self.assertEqual(cards[1]["saving"], 51.89)

    def test_piece_price(self):
        self.box.base_unit_count = 36
        cards = self._block(self.box, self.product_a)["cards"]
        self.assertEqual(cards[0]["piece_price"], 24.90)
        self.assertFalse(cards[2]["piece_price"])

    def test_skipped_products(self):
        unpublished = self._create_product("Unpublished", 10, is_published=False)
        not_sold = self._create_product("Not sold", 10, sale_ok=False)
        other_site = self._create_product(
            "Other site", 10, website_id=self.env["website"].create({"name": "Other"}).id
        )
        attribute = self.env["product.attribute"].create({
            "name": "Size",
            "value_ids": [Command.create({"name": "S"}), Command.create({"name": "L"})],
        })
        variants = self._create_product("Variants", 10, attribute_line_ids=[Command.create({
            "attribute_id": attribute.id,
            "value_ids": [Command.set(attribute.value_ids.ids)],
        })])
        deleted = self._create_product("Deleted", 10)
        entries = self._entries(
            unpublished, not_sold, other_site, self.product_a, variants, deleted, self.box
        )
        deleted_id = deleted.id
        deleted.unlink()
        block = self.website._get_formula_block(entries, self.pricelist)
        self.assertEqual(len(block["cards"]), 5)
        self.assertEqual(
            [s["product_tmpl_id"] for s in block["skipped"]],
            [unpublished.id, not_sold.id, other_site.id, variants.id, deleted_id],
        )
        self.assertTrue(all(s["reason"] for s in block["skipped"]))

    def test_products_needing_a_choice_skipped(self):
        combo = self.env["product.combo"].create({
            "name": "Combo",
            "combo_item_ids": [Command.create({
                "product_id": self.empty_1.product_variant_id.id,
            })],
        })
        combo_product = self._create_product(
            "Combo", 50, type="combo", combo_ids=[Command.set(combo.ids)]
        )
        attribute = self.env["product.attribute"].create({
            "name": "Finish",
            "create_variant": "no_variant",
            "value_ids": [Command.create({"name": "Matt"}), Command.create({"name": "Gloss"})],
        })
        choice = self._create_product("Choice", 10, attribute_line_ids=[Command.create({
            "attribute_id": attribute.id,
            "value_ids": [Command.set(attribute.value_ids.ids)],
        })])
        self.assertEqual(len(choice.product_variant_ids), 1)
        block = self._block(combo_product, self.product_a, choice)
        self.assertEqual(len(block["cards"]), 3)
        self.assertEqual(
            [s["product_tmpl_id"] for s in block["skipped"]], [combo_product.id, choice.id]
        )

    def test_breakpoints_of_every_base_pricelist(self):
        bases = self._create_pricelist("Base 1", self.chf), self._create_pricelist("Base 2", self.chf)
        self._create_line(self.empty_1, 3, 9.0, pricelist=bases[0])
        self._create_line(self.empty_1, 25, 8.0, pricelist=bases[1])
        for min_quantity, base in zip((1, 20), bases):
            self._create_line(
                self.empty_1, min_quantity, 0, compute_price="formula",
                base="pricelist", base_pricelist_id=base.id,
            )
        cards = self._block(self.empty_1)["cards"]
        self.assertEqual([card["min_qty"] for card in cards], [1, 20])
        self.assertEqual(cards[0]["tiers"], [[1, 10.0], [3, 9.0], [20, 10.0], [25, 8.0]])

    def test_min_label_agrees_with_quantity(self):
        cards = self._block(self.product_a)["cards"]
        self.assertEqual([card["uom_label"] for card in cards], ["Unit", "Units", "Units"])

    def test_min_label_uses_unit_of_measure(self):
        box_uom = self.env["uom.uom"].create({
            "name": "Boxes",
            "formula_singular_name": "Box",
            "category_id": self.env.ref("uom.product_uom_categ_unit").id,
            "uom_type": "bigger",
            "factor_inv": 36,
        })
        self.box.write({"uom_id": box_uom.id, "uom_po_id": box_uom.id})
        cards = self._block(self.box)["cards"]
        self.assertEqual([card["uom_label"] for card in cards], ["Box", "Boxes"])
        # Sans nom au singulier renseigné, le nom de l'unité est repris.
        box_uom.formula_singular_name = False
        self.assertEqual(self._block(self.box)["cards"][0]["uom_label"], "Boxes")
