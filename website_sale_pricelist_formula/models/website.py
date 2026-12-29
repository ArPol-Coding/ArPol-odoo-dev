# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import math

from odoo import _, fields, models

SPECIFIC_RULES = ("0_product_variant", "1_product")
# Quantité de calcul d'un prix unitaire TTC non arrondi (compute_all arrondit le total).
TAX_PRECISION_QTY = 10000


class Website(models.Model):
    _inherit = "website"

    def _get_formula_block(self, entries, pricelist=None):
        """Cartes d'achat d'une séquence de produits, selon la liste de prix du visiteur.

        :param list entries: ``[{'id': <product.template id>, 'sequence': <int>}]``
        :param pricelist: liste de prix, celle du visiteur par défaut
        :return: ``{'cards': [...], 'skipped': [...]}``
        """
        self.ensure_one()
        website = self.with_company(self.company_id)
        pricelist = (website.pricelist_id if pricelist is None else pricelist).sudo()
        cards, skipped = [], []
        for entry in sorted(entries, key=lambda e: e["sequence"]):
            product = website.env["product.template"].sudo().browse(entry["id"]).exists()
            reason = website._get_formula_skip_reason(product)
            product_cards = [] if reason else website._get_formula_cards(product, pricelist)
            if not reason and not product_cards:
                reason = _("The price is zero in the current pricelist.")
            cards += product_cards
            if reason:
                skipped.append({
                    "product_tmpl_id": entry["id"],
                    "name": product.display_name or f"#{entry['id']}",
                    "reason": reason,
                })
        return {"cards": cards, "skipped": skipped}

    def _get_formula_skip_reason(self, product):
        """Raison pour laquelle le produit ne peut pas être acheté ici, ou False."""
        self.ensure_one()
        if not product:
            return _("The product no longer exists.")
        if product.website_id and product.website_id != self:
            return _("The product belongs to another website.")
        if product.company_id and product.company_id != self.company_id:
            return _("The product belongs to another company.")
        if not product.active or not product.sale_ok:
            return _("The product cannot be sold.")
        if not product.is_published:
            return _("The product is not published.")
        if len(product.product_variant_ids) != 1:
            return _("Products with several variants are not supported.")
        values = product.attribute_line_ids.product_template_value_ids._only_active()
        needs_choice = any(value.is_custom for value in values) or any(
            len(line.product_template_value_ids._only_active()) > 1
            for line in product.attribute_line_ids
        )
        if product.type == "combo" or needs_choice:
            return _("Products that need a choice before purchase are not supported.")
        return False

    def _get_formula_cards(self, product, pricelist):
        """Une carte par ligne propre au produit, ou une carte de repli s'il n'en a aucune."""
        variant = product.product_variant_id
        currency = pricelist.currency_id or self.currency_id
        reference_price = self._get_formula_display_price(
            product.currency_id._convert(
                product.list_price, currency, self.company_id, round=False
            ),
            variant,
            currency,
        )
        tiers, lines = [], []
        for quantity in self._get_formula_quantities(variant, pricelist):
            price, rule_id = pricelist._get_product_price_rule(
                variant, quantity, currency=currency
            )
            price = self._get_formula_display_price(price, variant, currency)
            tiers.append([quantity, price])
            rule = self.env["product.pricelist.item"].sudo().browse(rule_id)
            is_new = rule not in [line[0] for line in lines]
            if rule and rule.applied_on in SPECIFIC_RULES and is_new:
                lines.append((rule, quantity, price))
        if not lines:
            lines = [(self.env["product.pricelist.item"], *tiers[0])]
        return [
            self._prepare_formula_card(
                product, rule, quantity, price, reference_price, currency, tiers
            )
            for rule, quantity, price in lines
            if not currency.is_zero(price)
        ]

    def _get_formula_quantities(self, variant, pricelist):
        """Quantités entières à partir desquelles le prix du produit peut changer."""
        quantities, seen, todo = {1}, self.env["product.pricelist"], pricelist
        while todo:
            current = todo[0]
            seen |= current
            rules = current._get_applicable_rules(variant, fields.Datetime.now())
            quantities |= {math.ceil(q) for q in rules.mapped("min_quantity") if q > 1}
            todo |= rules.filtered(lambda rule: rule.base == "pricelist").base_pricelist_id
            todo -= seen
        return sorted(quantities)

    def _get_formula_display_price(self, price, variant, currency):
        """Prix unitaire hors ou toutes taxes selon le réglage du site.

        Il n'est pas arrondi : le panier multiplie lui aussi le prix exact par la quantité.
        """
        product_taxes = variant.taxes_id._filter_taxes_by_company(self.company_id)
        if not product_taxes:
            return round(price, 8)
        taxes = self.fiscal_position_id.sudo().map_tax(product_taxes)
        price = variant._get_tax_included_unit_price_from_price(
            price, product_taxes, product_taxes_after_fp=taxes
        )
        tax_excluded = self.show_line_subtotals_tax_selection == "tax_excluded"
        amounts = taxes.compute_all(
            price, currency, TAX_PRECISION_QTY, variant, self.env.user.partner_id
        )
        total = amounts["total_excluded" if tax_excluded else "total_included"]
        return round(total / TAX_PRECISION_QTY, 8)

    def _prepare_formula_card(
        self, product, rule, quantity, price, reference_price, currency, tiers
    ):
        saving = currency.round(quantity * (reference_price - price)) if rule else 0
        pieces = product.base_unit_count
        if rule.formula_image:
            image_url = f"/shop/formulas/image/{rule.id}?unique={int(rule.write_date.timestamp())}"
        else:
            image_url = self.image_url(product, "image_1024")
        return {
            "item_id": rule.id,
            "product_tmpl_id": product.id,
            "product_id": product.product_variant_id.id,
            "name": rule.formula_name or ("" if rule else product.name),
            "description": rule.formula_description or "",
            "highlight": rule.formula_highlight,
            "image_url": image_url,
            "min_qty": quantity,
            "default_qty": quantity,
            "uom_name": product.uom_name,
            # Nom d'unité accordé avec la quantité minimale de la carte.
            "uom_label": (quantity == 1 and product.uom_id.formula_singular_name)
            or product.uom_name,
            "unit_price": price,
            "reference_price": reference_price,
            "piece_price": currency.round(price / pieces) if pieces > 1 else 0,
            "total": currency.round(quantity * price),
            "saving": max(saving, 0),
            "currency": currency,
            "tiers": tiers,
            "has_saving": bool(rule),
        }
