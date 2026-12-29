/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { formatFloat } from "@web/core/utils/numbers";
import { closestScrollableY } from "@web/core/utils/scrolling";
import { computeTier, parseQuantity } from "./tiers";

const SLIDE_DURATION = 250;
// Durée pendant laquelle le sélecteur est maintenu : le menu du thème finit alors de s'effacer.
const HOLD_DURATION = 1000;
// Un geste du visiteur reprend la main sur le défilement.
const HOLD_STOP_EVENTS = ["touchstart", "wheel", "keydown", "mousedown"];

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
        this._finishSlide();
        this._releaseSelector();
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
        this._finishSlide();
        this._releaseSelector();
        const fromRect = cardEl.classList.contains("s_pricelist_formula_open")
            ? cardEl.querySelector(".s_pricelist_formula_qty").getBoundingClientRect()
            : null;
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
        if (targetEl !== cardEl && fromRect) {
            this._slideFrom(fromRect, targetEl);
        }
        if (targetEl !== cardEl && focusedClass && focusedClass !== "s_pricelist_formula_head") {
            // La carte quittée est masquée : le focus passe au même bouton de la nouvelle carte.
            targetEl.querySelector(`.${focusedClass}`).focus({ preventScroll: true });
        }
        return tier;
    },
    /**
     * Fait glisser la vue d'une carte à l'autre. Cartes empilées (mobile) : la page est recalée pour
     * que le sélecteur de quantité reste sous le doigt, et ce sont les cartes qui glissent derrière
     * lui. Cartes côte à côte : le sélecteur glisse jusqu'à sa nouvelle carte.
     *
     * @private
     * @param {DOMRect} fromRect position du champ de quantité de la carte quittée
     * @param {HTMLElement} targetEl carte ouverte
     */
    _slideFrom(fromRect, targetEl) {
        const formEl = targetEl.querySelector(".s_pricelist_formula_form");
        const inputEl = targetEl.querySelector(".s_pricelist_formula_qty");
        const rowEl = this._getArea().firstElementChild;
        let toRect = inputEl.getBoundingClientRect();
        // Déplacement apparent des cartes dû au recalage de la page.
        let shift = 0;
        if (Math.abs(fromRect.left - toRect.left) < 1) {
            const scroller = closestScrollableY(this.el) || document.scrollingElement;
            const top = scroller.scrollTop + toRect.top - fromRect.top;
            scroller.scrollTo({ top, behavior: "instant" });
            const scrolledRect = inputEl.getBoundingClientRect();
            shift = toRect.top - scrolledRect.top;
            toRect = scrolledRect;
            this._holdSelector(inputEl, scroller, toRect.top);
        }
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            return;
        }
        // Écart restant, non nul côte à côte ou si la page ne peut pas défiler assez.
        const dx = fromRect.left - toRect.left;
        const dy = fromRect.top - toRect.top;
        const apply = (progress) => {
            const left = 1 - progress;
            rowEl.style.transform = left ? `translateY(${shift * left}px)` : "";
            formEl.style.transform = left
                ? `translate(${dx * left}px, ${(dy - shift) * left}px)`
                : "";
            // Une carte coupe ce qui dépasse : le temps du glissement, le sélecteur doit en sortir.
            targetEl.classList.toggle("s_pricelist_formula_sliding", Boolean(left));
        };
        let startTime;
        const step = (time) => {
            startTime ??= time;
            const elapsed = Math.min((time - startTime) / SLIDE_DURATION, 1);
            apply(1 - (1 - elapsed) ** 3);
            if (elapsed < 1) {
                this.slide.frame = requestAnimationFrame(step);
            } else {
                this.slide = null;
            }
        };
        apply(0);
        this.slide = { apply, frame: requestAnimationFrame(step) };
    },
    /**
     * Certains menus s'effacent au défilement et la page remonte d'autant, un instant plus tard :
     * le défilement est alors corrigé pour que le sélecteur ne bouge pas.
     *
     * @private
     * @param {HTMLElement} inputEl champ de quantité de la carte ouverte
     * @param {Element} scroller élément qui défile
     * @param {number} top position à conserver dans la fenêtre
     */
    _holdSelector(inputEl, scroller, top) {
        const hold = { frame: null };
        hold.stop = () => this._releaseSelector();
        for (const name of HOLD_STOP_EVENTS) {
            window.addEventListener(name, hold.stop, { capture: true, passive: true });
        }
        const startTime = performance.now();
        const correct = () => {
            const drift = inputEl.getBoundingClientRect().top - top;
            if (Math.abs(drift) >= 1) {
                scroller.scrollTo({ top: scroller.scrollTop + drift, behavior: "instant" });
            }
        };
        // Le menu modifie le style de la page : corriger avant qu'elle soit redessinée.
        hold.observer = new MutationObserver(correct);
        const mainEl = this.el.closest("main");
        if (mainEl) {
            hold.observer.observe(mainEl, { attributeFilter: ["style"] });
        }
        const step = () => {
            correct();
            if (performance.now() - startTime < HOLD_DURATION) {
                hold.frame = requestAnimationFrame(step);
            } else {
                this._releaseSelector();
            }
        };
        hold.frame = requestAnimationFrame(step);
        this.hold = hold;
    },
    /**
     * @private
     */
    _releaseSelector() {
        if (!this.hold) {
            return;
        }
        cancelAnimationFrame(this.hold.frame);
        this.hold.observer.disconnect();
        for (const name of HOLD_STOP_EVENTS) {
            window.removeEventListener(name, this.hold.stop, { capture: true });
        }
        this.hold = null;
    },
    /**
     * Termine d'un coup un glissement en cours, avant de mesurer ou de retirer les cartes.
     *
     * @private
     */
    _finishSlide() {
        if (this.slide) {
            cancelAnimationFrame(this.slide.frame);
            this.slide.apply(1);
            this.slide = null;
        }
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
