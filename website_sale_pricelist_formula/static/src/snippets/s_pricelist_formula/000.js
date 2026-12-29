/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { formatFloat } from "@web/core/utils/numbers";
import { computeTier, parseQuantity } from "./tiers";

const PricelistFormula = publicWidget.Widget.extend({
    selector: ".s_pricelist_formula",
    disabledInEditableMode: false,
    read_events: {
        "click .s_pricelist_formula_head": "_onHeadClick",
        "keydown .s_pricelist_formula_head": "_onHeadKeydown",
        "mousedown .s_pricelist_formula_form button": "_onButtonMousedown",
        "click .s_pricelist_formula_minus": "_onStepClick",
        "click .s_pricelist_formula_plus": "_onStepClick",
        "change .s_pricelist_formula_qty": "_onQuantityChange",
        "submit .s_pricelist_formula_form": "_onSubmit",
    },

    /**
     * @override
     */
    async willStart() {
        await this._super(...arguments);
        let products = [];
        try {
            products = JSON.parse(this.el.dataset.products || "[]");
        } catch {
            // Attribut illisible : le bloc est traité comme vide.
        }
        this.block = { html: "", skipped: [] };
        if (products.length) {
            try {
                this.block = await rpc("/shop/formulas/render", { products });
            } catch {
                // Route injoignable : le visiteur ne doit pas voir un bloc vide.
            }
        }
    },
    /**
     * @override
     */
    async start() {
        await this._super(...arguments);
        this._withoutHistory(() => this._render());
    },
    /**
     * @override
     */
    destroy() {
        // Les cartes ne doivent jamais être enregistrées dans la page.
        this._withoutHistory(() => {
            this._getArea()?.replaceChildren();
            this.el.classList.remove("d-none");
        });
        this._super(...arguments);
    },

    //--------------------------------------------------------------------------
    // Private
    //--------------------------------------------------------------------------

    /**
     * @private
     */
    _getArea() {
        return this.el.querySelector(".s_pricelist_formula_cards");
    },
    /**
     * Modifie le DOM sans créer d'étape d'annulation dans l'éditeur.
     *
     * @private
     */
    _withoutHistory(callback) {
        const editor = this.options.wysiwyg && this.options.wysiwyg.odooEditor;
        editor && editor.observerUnactive();
        callback();
        editor && editor.observerActive();
    },
    /**
     * @private
     */
    _render() {
        const areaEl = this._getArea();
        if (!areaEl) {
            return;
        }
        const { html, skipped } = this.block;
        // Le HTML vient du gabarit QWeb du serveur, déjà échappé.
        areaEl.innerHTML = html;
        if (this.editableMode) {
            areaEl.setAttribute("contenteditable", "false");
            this._renderEditorMessages(areaEl, html, skipped);
        } else {
            this.el.classList.toggle("d-none", !html);
        }
    },
    /**
     * @private
     */
    _renderEditorMessages(areaEl, html, skipped) {
        const messages = skipped.map(({ name, reason }) => `${name}: ${reason}`);
        if (!html && !messages.length) {
            messages.push(_t("Select products in the block options."));
        }
        for (const message of messages) {
            const alertEl = document.createElement("div");
            alertEl.className = "alert alert-info mt-3 mb-0";
            alertEl.textContent = message;
            areaEl.append(alertEl);
        }
    },
    /**
     * @private
     */
    _getProductCards(cardEl) {
        const id = cardEl.dataset.productTmplId;
        return [
            ...this.el.querySelectorAll(
                `.s_pricelist_formula_card[data-product-tmpl-id="${id}"]`
            ),
        ];
    },
    /**
     * Ouvre une seule carte dans tout le bloc.
     *
     * @private
     */
    _openCard(cardEl) {
        for (const el of this.el.querySelectorAll(".s_pricelist_formula_card")) {
            const isOpen = el === cardEl;
            el.classList.toggle("s_pricelist_formula_open", isOpen);
            el.querySelector(".s_pricelist_formula_form").classList.toggle("d-none", !isOpen);
            el.querySelector(".s_pricelist_formula_head").setAttribute("aria-expanded", isOpen);
        }
    },
    /**
     * Ouvre la carte du palier atteint et met à jour le total et l'économie.
     *
     * @private
     */
    _applyQuantity(cardEl, value) {
        const quantity = parseQuantity(value);
        const focusedClass = [...(cardEl.contains(document.activeElement)
            ? document.activeElement.classList : [])].find((c) => c.startsWith("s_pricelist_"));
        const cardEls = this._getProductCards(cardEl);
        const { tiers, referencePrice, hasSaving, decimals } = cardEl.dataset;
        const tier = computeTier(
            JSON.parse(tiers),
            cardEls.map((el) => parseInt(el.dataset.minQty)),
            quantity,
            {
                referencePrice: parseFloat(referencePrice),
                hasSaving: Boolean(hasSaving),
                decimals: parseInt(decimals),
            }
        );
        const targetEl = cardEls[tier.index];
        targetEl.querySelector(".s_pricelist_formula_qty").value = quantity;
        this._setAmount(targetEl.querySelector(".s_pricelist_formula_total"), tier.total, decimals);
        const savingEl = targetEl.querySelector(".s_pricelist_formula_saving");
        this._setAmount(savingEl, tier.saving, decimals);
        savingEl.classList.toggle("d-none", !tier.saving);
        targetEl.querySelector("[type=submit]").disabled = !(tier.unitPrice > 0);
        this._openCard(targetEl);
        if (targetEl !== cardEl && focusedClass && focusedClass !== "s_pricelist_formula_head") {
            // La carte quittée est masquée : le focus passe au même bouton de la nouvelle carte.
            targetEl.querySelector(`.${focusedClass}`).focus();
        }
        return tier;
    },
    /**
     * @private
     */
    _setAmount(el, amount, decimals) {
        el.querySelector(".oe_currency_value").textContent = formatFloat(amount, {
            digits: [16, parseInt(decimals)],
        });
    },

    //--------------------------------------------------------------------------
    // Handlers
    //--------------------------------------------------------------------------

    /**
     * @private
     */
    _onHeadClick(ev) {
        const cardEl = ev.currentTarget.closest(".s_pricelist_formula_card");
        if (!cardEl.classList.contains("s_pricelist_formula_open")) {
            const { dataset } = cardEl.querySelector(".s_pricelist_formula_qty");
            this._applyQuantity(cardEl, dataset.default);
        }
    },
    /**
     * @private
     */
    _onHeadKeydown(ev) {
        if (["Enter", " "].includes(ev.key)) {
            ev.preventDefault();
            this._onHeadClick(ev);
        }
    },
    /**
     * Garde le focus dans le champ de quantité : le quitter changerait de carte, et le bouton
     * disparaîtrait sous le curseur avant le clic.
     *
     * @private
     */
    _onButtonMousedown(ev) {
        ev.preventDefault();
    },
    /**
     * @private
     */
    _onStepClick(ev) {
        const buttonEl = ev.currentTarget;
        const cardEl = buttonEl.closest(".s_pricelist_formula_card");
        const step = buttonEl.classList.contains("s_pricelist_formula_plus") ? 1 : -1;
        const quantity = parseQuantity(cardEl.querySelector(".s_pricelist_formula_qty").value);
        this._applyQuantity(cardEl, quantity + step);
    },
    /**
     * @private
     */
    _onQuantityChange(ev) {
        this._applyQuantity(
            ev.currentTarget.closest(".s_pricelist_formula_card"),
            ev.currentTarget.value
        );
    },
    /**
     * @private
     */
    _onSubmit(ev) {
        if (this.editableMode) {
            ev.preventDefault();
            return;
        }
        // La quantité peut être validée sans quitter le champ : elle n'est pas encore appliquée.
        const inputEl = ev.currentTarget.querySelector(".s_pricelist_formula_qty");
        const cardEl = ev.currentTarget.closest(".s_pricelist_formula_card");
        inputEl.value = parseQuantity(inputEl.value);
        if (!(this._applyQuantity(cardEl, inputEl.value).unitPrice > 0)) {
            ev.preventDefault();
        }
    },
});

publicWidget.registry.PricelistFormula = PricelistFormula;

export default PricelistFormula;
