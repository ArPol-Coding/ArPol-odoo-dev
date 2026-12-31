/** @odoo-module **/

import { rpc } from "@web/core/network/rpc";

// The switcher is a fixed developer tool rendered outside #wrapwrap, so a
// regular publicWidget would not necessarily be started by the website root.
document.addEventListener("change", async (event) => {
    const select = event.target.closest?.("#geoip_country_switcher select");
    if (!select) {
        return;
    }
    select.disabled = true;
    try {
        await rpc("/website_geoip_country_switcher/set", {
            country_code: select.value,
        });
        // Reload so pricelists, prices and server-rendered blocks use the
        // new session country.
        window.location.reload();
    } finally {
        select.disabled = false;
    }
});
