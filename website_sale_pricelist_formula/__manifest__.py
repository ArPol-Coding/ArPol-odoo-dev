# @author: Armand Polmard (contact@arpol.fr)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "Website Sale Pricelist Formulas",
    "version": "18.0.1.1.2",
    "category": "Website",
    "summary": "Website block showing one purchase card per pricelist line of the selected products",
    "author": "Armand Polmard",
    "website": "https://arpol.fr",
    "depends": ["website_sale"],
    "data": [
        "data/uom_data.xml",
        "views/uom_uom_views.xml",
        "views/product_pricelist_views.xml",
        "views/templates.xml",
        "views/snippets.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "website_sale_pricelist_formula/static/src/snippets/s_pricelist_formula/tiers.js",
            "website_sale_pricelist_formula/static/src/snippets/s_pricelist_formula/000.js",
            "website_sale_pricelist_formula/static/src/snippets/s_pricelist_formula/000.scss",
        ],
        "website.assets_wysiwyg": [
            "website_sale_pricelist_formula/static/src/snippets/s_pricelist_formula/options.js",
            "website_sale_pricelist_formula/static/src/snippets/s_pricelist_formula/options.scss",
        ],
    },
    "installable": True,
    "application": False,
    "license": "AGPL-3",
}
