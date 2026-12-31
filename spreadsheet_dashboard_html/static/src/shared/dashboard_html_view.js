/** @odoo-module */

import { Component, useEffect, useExternalListener, useRef } from "@odoo/owl";
import { buildDashboardSrcdoc } from "./html_sanitizer";
import { applyCellValues, applyRanges, getCellValues } from "./cell_values";

/**
 * Affiche la page HTML d'un tableau de bord dans un iframe sans script. Le document de l'iframe
 * reste accessible au parent (allow-same-origin sans allow-scripts) : les valeurs sont mises à
 * jour sur place à chaque évaluation du tableur, sans recharger la page.
 */
export class DashboardHtmlView extends Component {
    static template = "spreadsheet_dashboard_html.DashboardHtmlView";
    static props = {
        html: String,
        model: Object,
        onEscape: { type: Function, optional: true },
    };

    setup() {
        this.frame = useRef("frame");
        this.watchedDocuments = new WeakSet();
        this.srcdoc = buildDashboardSrcdoc(this.props.html);
        useEffect(
            () => {
                const model = this.props.model;
                const refresh = () => this.refreshValues();
                model.on("update", this, refresh);
                return () => model.off("update", this, refresh);
            },
            () => [this.props.model]
        );
        // À l'impression, l'iframe prend la hauteur de la page entière : sinon seule la partie
        // visible à l'écran serait imprimée.
        useExternalListener(window, "beforeprint", () => this.expandForPrint());
        useExternalListener(window, "afterprint", () => this.restoreAfterPrint());
    }

    expandForPrint() {
        const frame = this.frame.el;
        const doc = frame && frame.contentDocument;
        if (doc && doc.documentElement) {
            this.refreshValues();
            frame.style.height = `${doc.documentElement.scrollHeight}px`;
            frame.style.flex = "none";
        }
    }

    restoreAfterPrint() {
        const frame = this.frame.el;
        if (frame) {
            frame.style.height = "";
            frame.style.flex = "";
        }
    }

    onLoad() {
        this.refreshValues();
    }

    /**
     * Le focus dans la page ne doit pas priver la fenêtre de la touche Échap (plein écran de
     * repli). Le document de l'iframe peut être remplacé après son premier chargement : il est
     * vérifié à chaque mise à jour, pas seulement au chargement.
     */
    watchEscape(doc) {
        if (this.watchedDocuments.has(doc)) {
            return;
        }
        this.watchedDocuments.add(doc);
        doc.addEventListener("keydown", (ev) => {
            if (ev.key === "Escape" && this.props.onEscape) {
                this.props.onEscape();
            }
        });
    }

    refreshValues() {
        const doc = this.frame.el && this.frame.el.contentDocument;
        if (doc && doc.body) {
            this.watchEscape(doc);
            applyCellValues(doc, getCellValues(this.props.model));
            applyRanges(doc, this.props.model);
        }
    }
}
