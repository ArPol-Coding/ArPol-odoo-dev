/** @odoo-module */

import { Component, useEffect, useRef } from "@odoo/owl";
import { buildDashboardSrcdoc } from "./html_sanitizer";
import { applyCellValues, getCellValues } from "./cell_values";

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
    };

    setup() {
        this.frame = useRef("frame");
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
    }

    onLoad() {
        this.refreshValues();
    }

    refreshValues() {
        const doc = this.frame.el && this.frame.el.contentDocument;
        if (doc && doc.body) {
            applyCellValues(doc, getCellValues(this.props.model));
        }
    }
}
