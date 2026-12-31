/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { PublicReadonlySpreadsheet } from "@spreadsheet/public_readonly_app/public_readonly";
import { DashboardHtmlView } from "../shared/dashboard_html_view";

patch(PublicReadonlySpreadsheet, {
    components: { ...PublicReadonlySpreadsheet.components, DashboardHtmlView },
    props: { ...PublicReadonlySpreadsheet.props, htmlUrl: { type: String, optional: true } },
});

patch(PublicReadonlySpreadsheet.prototype, {
    async createModel() {
        await super.createModel(...arguments);
        this.htmlContent = "";
        if (this.props.htmlUrl) {
            const { html } = await this.http.get(this.props.htmlUrl);
            this.htmlContent = (html || "").trim() ? html : "";
        }
    },
});
