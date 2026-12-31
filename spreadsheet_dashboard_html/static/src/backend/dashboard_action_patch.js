/** @odoo-module */

import { onWillUnmount, useExternalListener, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { SpreadsheetDashboardAction } from "@spreadsheet_dashboard/bundle/dashboard_action/dashboard_action";
import { DashboardHtmlSwitch } from "./dashboard_html_switch";

const FULLSCREEN_CLASS = "o_spreadsheet_dashboard_fullscreen";

patch(SpreadsheetDashboardAction, {
    components: { ...SpreadsheetDashboardAction.components, DashboardHtmlSwitch },
});

patch(SpreadsheetDashboardAction.prototype, {
    setup() {
        super.setup(...arguments);
        this.fullscreen = useState({ active: false });
        useExternalListener(document, "fullscreenchange", () =>
            this.setFullscreen(Boolean(document.fullscreenElement))
        );
        // Plein écran de repli (sans API navigateur) : Échap le quitte.
        // En capture : certains modules traitent Échap avant la phase de remontée.
        useExternalListener(
            window,
            "keydown",
            (ev) => ev.key === "Escape" && this.exitFallbackFullscreen(),
            {
                capture: true,
            }
        );
        onWillUnmount(() => {
            if (document.fullscreenElement) {
                document.exitFullscreen().catch(() => {});
            }
            this.setFullscreen(false);
        });
    },

    get fullscreenTitle() {
        return this.fullscreen.active ? _t("Exit full screen") : _t("Full screen");
    },

    exitFallbackFullscreen() {
        if (this.fullscreen.active && !document.fullscreenElement) {
            this.setFullscreen(false);
        }
    },

    setFullscreen(active) {
        this.fullscreen.active = active;
        document.body.classList.toggle(FULLSCREEN_CLASS, active);
    },

    /**
     * Le plein écran vise la page entière : les listes déroulantes des filtres sont rendues hors
     * du conteneur de l'action et resteraient invisibles sur cet élément seul.
     */
    async toggleFullscreen() {
        if (this.fullscreen.active) {
            if (document.fullscreenElement) {
                await document.exitFullscreen();
            } else {
                this.setFullscreen(false);
            }
            return;
        }
        try {
            await document.documentElement.requestFullscreen();
        } catch {
            this.setFullscreen(true);
        }
    },
});
