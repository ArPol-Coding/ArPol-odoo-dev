===============================
Website Sale Pricelist Formulas
===============================

Website block that shows one purchase card per pricelist line of the selected products.

Configuration
=============

#. In *Sales > Products > Pricelists*, open a rule that targets a product and fill in the
   *Website Card* section: name, content, image and *Most Popular* ribbon.
#. In the Website Builder, drop the *Purchase Formulas* block (*Products* category).
#. In the block options, add the *Products* and drag them into the wanted order.

Behaviour
=========

* Cards follow the product sequence, then the minimum quantity. They use the pricelist of the
  visitor.
* A product without any line of its own gets one card, at the price Odoo applies for one unit
  (its sales price, unless a general rule applies).
* A product whose price is zero, or that cannot be bought on the website, gets no card. Editors
  see the reason in the block.
* Changing the quantity opens the card of the tier reached, among the cards of the same product.
  The view slides to that card and the quantity selector stays within reach (no animation when the
  visitor asks for reduced motion).
* Cards show the minimum quantity, e.g. *Min. 1 Unit* or *Min. 8 Units*. The singular comes from
  the *Singular Name* of the unit of measure, the plural from its name. Fill in the singular of
  your own units (*Box* for *Boxes*) and translate both.
* The saving compares the tier with the *Sales Price* of the product form, converted into the
  currency of the pricelist. It is hidden when it is not positive.
* The cart price is always computed by Odoo.
* *Base Unit Count* on the product (36 for a box of 36) adds a price per piece.

Limitations
===========

* Products with several variants, combos and products that need an attribute choice are not
  supported.
* Shipping costs are not included.
