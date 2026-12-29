/** @odoo-module **/

import options from "@web_editor/js/editor/snippets.options";

/**
 * Liste de produits triable : le many2many de l'éditeur, avec les poignées de tri de we-list.
 */
const ProductSequenceUserValueWidget = options.userValueWidgetsRegistry["we-many2many"].extend({
    /**
     * @override
     */
    init() {
        this._super(...arguments);
        this.tagName = "we-product-sequence";
    },
    /**
     * @override
     */
    async start() {
        await this._super(...arguments);
        delete this.listWidget.el.dataset.unsortable;
    },
});
options.userValueWidgetsRegistry["we-product-sequence"] = ProductSequenceUserValueWidget;

options.registry.PricelistFormula = options.Class.extend({
    init() {
        this._super(...arguments);
        this.orm = this.bindService("orm");
        this.productNames = {};
    },

    //--------------------------------------------------------------------------
    // Options
    //--------------------------------------------------------------------------

    /**
     * Enregistre la séquence, renumérotée selon l'ordre de la liste.
     */
    async setProducts(previewMode, widgetValue, params) {
        const products = JSON.parse(widgetValue || "[]");
        for (const { id, display_name } of products) {
            this.productNames[id] = display_name;
        }
        this.$target[0].dataset.products = JSON.stringify(
            products.map(({ id }, index) => ({ id, sequence: index + 1 }))
        );
        await this._refreshPublicWidgets();
    },

    //--------------------------------------------------------------------------
    // Private
    //--------------------------------------------------------------------------

    /**
     * @override
     */
    async _computeWidgetState(methodName, params) {
        if (methodName !== "setProducts") {
            return this._super(...arguments);
        }
        const products = JSON.parse(this.$target[0].dataset.products || "[]");
        products.sort((a, b) => a.sequence - b.sequence);
        const missingIds = products.map(({ id }) => id).filter((id) => !this.productNames[id]);
        if (missingIds.length) {
            const records = await this.orm.searchRead(
                "product.template",
                [["id", "in", missingIds]],
                ["display_name"],
                { context: { active_test: false } }
            );
            for (const { id, display_name } of records) {
                this.productNames[id] = display_name;
            }
        }
        return JSON.stringify(
            products.map(({ id }) => {
                const name = this.productNames[id] || `#${id}`;
                return { id, name, display_name: name };
            })
        );
    },
});
