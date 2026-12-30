/** @odoo-module */

// Defense en profondeur : l'iframe est déjà sans script (sandbox) et sous CSP ; ce filtre retire
// en plus tout ce qui pourrait charger, soumettre ou naviguer.

const FORBIDDEN_TAGS = [
    "script",
    "iframe",
    "frame",
    "frameset",
    "object",
    "embed",
    "applet",
    "link",
    "meta",
    "base",
    "form",
    "input",
    "button",
    "select",
    "textarea",
    "audio",
    "video",
    "source",
    "track",
    "template",
    "noscript",
    "title",
];
const URL_ATTRIBUTES = [
    "href",
    "xlink:href",
    "src",
    "srcset",
    "action",
    "formaction",
    "poster",
    "background",
    "data",
    "ping",
];
// Seuls sont admis : une ancre interne et une image écrite en data:.
const ALLOWED_URL = /^(#|data:image\/(png|jpe?g|gif|webp|svg\+xml)[;,])/i;

export const CONTENT_SECURITY_POLICY = [
    "default-src 'none'",
    "img-src data:",
    "font-src data:",
    "style-src 'unsafe-inline'",
    "base-uri 'none'",
    "form-action 'none'",
].join("; ");

const BASE_STYLE = `
    html, body { margin: 0; }
    body { padding: 16px; font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
           font-size: 14px; color: #212529; background: #fff; }
    * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    @media print { body { padding: 0; } }
`;

/**
 * @param {string} html
 * @returns {Document} document inerte (ni script ni ressource chargés)
 */
export function sanitizeDashboardDocument(html) {
    const doc = new DOMParser().parseFromString(html || "", "text/html");
    for (const el of doc.querySelectorAll(FORBIDDEN_TAGS.join(","))) {
        el.remove();
    }
    for (const el of doc.querySelectorAll("*")) {
        for (const attr of [...el.attributes]) {
            const name = attr.name.toLowerCase();
            if (name.startsWith("on")) {
                el.removeAttribute(attr.name);
            } else if (URL_ATTRIBUTES.includes(name) && !ALLOWED_URL.test(attr.value.trim())) {
                el.removeAttribute(attr.name);
            }
        }
    }
    return doc;
}

/**
 * @param {string} html page saisie par l'administrateur du tableau de bord
 * @returns {string} document complet pour l'attribut srcdoc de l'iframe
 */
export function buildDashboardSrcdoc(html) {
    const doc = sanitizeDashboardDocument(html);
    const headStyles = [...doc.head.querySelectorAll("style")].map((el) => el.outerHTML).join("");
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8">' +
        `<meta http-equiv="Content-Security-Policy" content="${CONTENT_SECURITY_POLICY}">` +
        `<style>${BASE_STYLE}</style>${headStyles}</head><body>${doc.body.innerHTML}</body></html>`
    );
}
