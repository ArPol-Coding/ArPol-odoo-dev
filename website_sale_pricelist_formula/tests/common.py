from odoo import Command


class FormulaCase:
    """Jeu de données commun : liste CHF, produit A (3 lignes), BOX (2), E1-E3 (aucune), Z (ligne à 0)."""

    @classmethod
    def _setup_formula_data(cls):
        cls.website = cls.env.ref("website.default_website")
        cls.website.show_line_subtotals_tax_selection = "tax_excluded"
        cls.chf = cls.env.ref("base.CHF")
        cls.usd = cls.env.ref("base.USD")
        (cls.chf + cls.usd).active = True
        cls.env.company.currency_id.active = True
        cls.env["product.pricelist"].search([]).active = False
        cls.pricelist = cls._create_pricelist("Formulas CHF", cls.chf)
        cls.product_a = cls._create_product("Product A", 39.90)
        cls.box = cls._create_product("Box", 1436.40)
        cls.empty_1 = cls._create_product("Empty 1", 10.0)
        cls.empty_2 = cls._create_product("Empty 2", 10.0)
        cls.empty_3 = cls._create_product("Empty 3", 10.0)
        cls.zero = cls._create_product("Zero", 10.0)
        cls.line_a1 = cls._create_line(cls.product_a, 1, 39.90, formula_name="Unit")
        cls.line_a8 = cls._create_line(cls.product_a, 8, 33.90, formula_name="Start")
        cls.line_a15 = cls._create_line(
            cls.product_a, 15, 29.90, formula_name="Practice", formula_highlight=True
        )
        cls.line_box1 = cls._create_line(cls.box, 1, 896.40)
        cls.line_box2 = cls._create_line(cls.box, 2, 880.00)
        cls.line_zero = cls._create_line(cls.zero, 0, 0.0)

    @classmethod
    def _create_pricelist(cls, name, currency):
        return cls.env["product.pricelist"].create({
            "name": name,
            "currency_id": currency.id,
            "website_id": cls.website.id,
            "company_id": cls.website.company_id.id,
            "selectable": True,
        })

    @classmethod
    def _create_product(cls, name, price, **values):
        product = cls.env["product.template"].create({
            "name": name,
            "type": "service",
            "list_price": price,
            "sale_ok": True,
            "is_published": True,
            "taxes_id": [Command.clear()],
            **values,
        })
        # Le prix de fiche est exprimé en CHF, comme sur la base cible.
        product.invalidate_recordset(["currency_id"])
        return product

    @classmethod
    def _create_line(cls, product, min_quantity, price, pricelist=None, **values):
        return cls.env["product.pricelist.item"].create({
            "pricelist_id": (pricelist or cls.pricelist).id,
            "applied_on": "1_product",
            "product_tmpl_id": product.id,
            "min_quantity": min_quantity,
            "compute_price": "fixed",
            "fixed_price": price,
            **values,
        })

    @classmethod
    def _entries(cls, *products):
        return [
            {"id": product.id, "sequence": sequence}
            for sequence, product in enumerate(products, start=1)
        ]
