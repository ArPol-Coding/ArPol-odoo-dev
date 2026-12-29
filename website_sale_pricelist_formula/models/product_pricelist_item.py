# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class ProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"

    formula_name = fields.Char(
        string="Formula Name",
        translate=True,
        help="Name of the purchase card shown on the website for this pricelist line.",
    )
    formula_description = fields.Text(
        string="Formula Content",
        translate=True,
        help="What the pack contains, shown on the purchase card.",
    )
    formula_image = fields.Image(
        string="Formula Image",
        max_width=1024,
        max_height=1024,
        help="Picture of the purchase card. The product image is used when empty.",
    )
    formula_highlight = fields.Boolean(
        string="Most Popular",
        help="Show the 'Most popular' ribbon on the purchase card.",
    )
