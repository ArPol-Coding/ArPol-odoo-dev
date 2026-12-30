/** @odoo-module */

export const MAPPING_SHEET_NAME = "_HTML";

const LOADING_VALUE = "Loading...";

/**
 * Lit la feuille de correspondance : colonne A = nom, colonne B = valeur.
 *
 * @param {object} model modèle o-spreadsheet du tableau de bord
 * @returns {Map<string, {text: string, state: string}>}
 */
export function getCellValues(model) {
    const values = new Map();
    const getters = model.getters;
    const sheetId = getters.getSheetIdByName(MAPPING_SHEET_NAME);
    if (!sheetId) {
        return values;
    }
    for (let row = 0; row < getters.getNumberRows(sheetId); row++) {
        const nameCell = getters.getEvaluatedCell({ sheetId, col: 0, row });
        const name = String(nameCell.value ?? "").trim();
        if (!name || values.has(name)) {
            continue;
        }
        const cell = getters.getEvaluatedCell({ sheetId, col: 1, row });
        if (cell.type === "error") {
            const loading = cell.value === LOADING_VALUE;
            values.set(name, {
                text: loading ? "…" : "#ERROR",
                state: loading ? "loading" : "error",
                title: loading ? "" : String(cell.message || cell.value || ""),
                number: null,
            });
        } else {
            values.set(name, {
                text: cell.formattedValue ?? "",
                state: "ok",
                title: "",
                number: typeof cell.value === "number" ? cell.value : null,
            });
        }
    }
    return values;
}

/**
 * Remplit les éléments [data-cell] ; la valeur est toujours posée comme du texte. Une valeur
 * numérique est aussi exposée en variable CSS --cell-value (nombre brut) : la page peut piloter
 * une largeur ou une hauteur sans script, par ex. height: calc(var(--cell-value) * 1%).
 *
 * @param {Document} doc
 * @param {Map<string, {text: string, state: string, title: string}>} values
 */
export function applyCellValues(doc, values) {
    for (const el of doc.querySelectorAll("[data-cell]")) {
        const name = (el.getAttribute("data-cell") || "").trim();
        const value = values.get(name) || {
            text: "#NAME?",
            state: "missing",
            title: `${name}: not found in the ${MAPPING_SHEET_NAME} sheet`,
            number: null,
        };
        if (el.textContent !== value.text) {
            el.textContent = value.text;
        }
        if (value.number === null) {
            el.style.removeProperty("--cell-value");
        } else {
            el.style.setProperty("--cell-value", String(value.number));
        }
        el.setAttribute("data-state", value.state);
        if (value.title) {
            el.setAttribute("title", value.title);
        } else {
            el.removeAttribute("title");
        }
    }
}
