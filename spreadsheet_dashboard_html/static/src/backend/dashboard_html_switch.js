/** @odoo-module */

import { Component, onWillStart, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { DashboardHtmlView } from "../shared/dashboard_html_view";

/**
 * Entoure l'affichage natif d'un tableau de bord : la page HTML le remplace si le champ est rempli,
 * sinon le contenu natif (slot) est rendu tel quel, sans élément DOM ajouté.
 */
export class DashboardHtmlSwitch extends Component {
    static template = "spreadsheet_dashboard_html.DashboardHtmlSwitch";
    static components = { DashboardHtmlView };
    static props = {
        dashboardId: Number,
        model: Object,
        isSample: { type: Boolean, optional: true },
        onEscape: { type: Function, optional: true },
        slots: Object,
    };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ html: "" });
        onWillStart(async () => {
            if (this.props.isSample) {
                return;
            }
            try {
                const [record] = await this.orm.read(
                    "spreadsheet.dashboard",
                    [this.props.dashboardId],
                    ["html_content"]
                );
                if (record && record.html_content && record.html_content.trim()) {
                    this.state.html = record.html_content;
                }
            } catch (error) {
                // L'affichage natif reste la valeur de repli.
                console.error("Dashboard HTML page not loaded", error);
            }
        });
    }
}
