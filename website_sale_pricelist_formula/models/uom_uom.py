# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class UomUom(models.Model):
    _inherit = "uom.uom"

    formula_singular_name = fields.Char(
        string="Singular Name",
        translate=True,
        help="Name used on the website when the quantity is one (e.g. 'Unit' for 'Units'). "
        "The name of the unit of measure is used when empty.",
    )
