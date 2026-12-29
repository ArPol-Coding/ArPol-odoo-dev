# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request

MAX_PRODUCTS = 20


class PricelistFormula(http.Controller):
    @http.route("/shop/formulas/render", type="json", auth="public", website=True)
    def formula_render(self, products=None):
        website = request.website
        block = {"cards": [], "skipped": []}
        if website.has_ecommerce_access():
            block = website._get_formula_block(self._parse_products(products))
        html = ""
        if block["cards"]:
            html = request.env["ir.qweb"]._render(
                "website_sale_pricelist_formula.formula_cards", {"cards": block["cards"]}
            )
        # Les raisons de masquage ne concernent que les éditeurs du site.
        is_editor = request.env.user.has_group("website.group_website_restricted_editor")
        return {"html": html, "skipped": block["skipped"] if is_editor else []}

    @http.route(
        "/shop/formulas/image/<int:item_id>", type="http", auth="public", website=True,
        sitemap=False,
    )
    def formula_image(self, item_id, **kwargs):
        website = request.website
        item = request.env["product.pricelist.item"].sudo().browse(item_id).exists()
        product = item.product_tmpl_id or item.product_id.product_tmpl_id
        if (
            not item.formula_image
            or not website.has_ecommerce_access()
            or item.pricelist_id != website.pricelist_id
            or website._get_formula_skip_reason(product)
        ):
            raise NotFound()
        stream = request.env["ir.binary"]._get_image_stream_from(item, "formula_image")
        return stream.get_response()

    def _parse_products(self, products):
        """Nettoie la séquence reçue du navigateur : ids entiers, sans doublon."""
        entries, seen = [], set()
        for position, product in enumerate(products if isinstance(products, list) else []):
            product_id = product.get("id") if isinstance(product, dict) else None
            if type(product_id) is not int or product_id <= 0 or product_id in seen:
                continue
            sequence = product.get("sequence")
            seen.add(product_id)
            entries.append({
                "id": product_id,
                "sequence": sequence if type(sequence) is int else position,
            })
        return entries[:MAX_PRODUCTS]
