/** @odoo-module */

export const MAPPING_SHEET_NAME = "_HTML";
// Une plage = une feuille dédiée, nommée _HTML_<nom> (data-range="<nom>").
export const RANGE_SHEET_PREFIX = "_HTML_";
export const MAX_RANGE_ROWS = 1000;
export const MAX_RANGE_COLS = 50;

const LOADING_VALUE = "Loading...";
const lastSignatures = new WeakMap();

/**
 * @returns {{text: string, state: string, title: string, number: number|null}}
 */
function readCell(getters, sheetId, col, row) {
    const cell = getters.getEvaluatedCell({ sheetId, col, row });
    if (cell.type === "error") {
        const loading = cell.value === LOADING_VALUE;
        return {
            text: loading ? "…" : "#ERROR",
            state: loading ? "loading" : "error",
            title: loading ? "" : String(cell.message || cell.value || ""),
            number: null,
        };
    }
    return {
        text: cell.formattedValue ?? "",
        state: "ok",
        title: "",
        number: typeof cell.value === "number" ? cell.value : null,
    };
}

/**
 * Lit la feuille de correspondance : colonne A = nom, colonne B = valeur.
 *
 * @param {object} model modèle o-spreadsheet du tableau de bord
 * @returns {Map<string, {text: string, state: string, title: string, number: number|null}>}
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
        values.set(name, readCell(getters, sheetId, 1, row));
    }
    return values;
}

/**
 * Lit le bloc de cellules d'une plage : toute la zone remplie de la feuille _HTML_<nom>, à
 * partir de A1 (les lignes et colonnes vides de fin sont écartées).
 *
 * @param {object} model
 * @param {string} name
 * @returns {{rows: object[][], truncated: boolean}|null} null si la feuille n'existe pas
 */
export function getRangeBlock(model, name) {
    const getters = model.getters;
    const sheetId = getters.getSheetIdByName(RANGE_SHEET_PREFIX + name);
    if (!sheetId) {
        return null;
    }
    const maxRow = Math.min(getters.getNumberRows(sheetId), MAX_RANGE_ROWS);
    const maxCol = Math.min(getters.getNumberCols(sheetId), MAX_RANGE_COLS);
    let lastRow = -1;
    let lastCol = -1;
    for (let row = 0; row < maxRow; row++) {
        for (let col = 0; col < maxCol; col++) {
            if (getters.getEvaluatedCell({ sheetId, col, row }).type !== "empty") {
                lastRow = Math.max(lastRow, row);
                lastCol = Math.max(lastCol, col);
            }
        }
    }
    const rows = [];
    for (let row = 0; row <= lastRow; row++) {
        const cells = [];
        for (let col = 0; col <= lastCol; col++) {
            cells.push(readCell(getters, sheetId, col, row));
        }
        rows.push(cells);
    }
    return {
        rows,
        truncated: lastRow === MAX_RANGE_ROWS - 1 || lastCol === MAX_RANGE_COLS - 1,
    };
}

function setCellElement(el, value) {
    el.textContent = value.text;
    if (value.number !== null) {
        el.style.setProperty("--cell-value", String(value.number));
        el.setAttribute("data-type", "number");
    }
    if (value.state !== "ok") {
        el.setAttribute("data-state", value.state);
    }
    if (value.title) {
        el.setAttribute("title", value.title);
    }
}

/**
 * Remplit un élément [data-range] avec le bloc : un <table> garde son <thead> et son style (le
 * <tbody> est refait) ; tout autre élément reçoit un <table>. Les valeurs sont posées comme du
 * texte, jamais comme du HTML.
 */
function renderBlock(el, name, block) {
    const doc = el.ownerDocument;
    let table = el;
    if (el.localName !== "table") {
        table = el.querySelector(":scope > table[data-range-table]");
        if (!table) {
            table = doc.createElement("table");
            table.setAttribute("data-range-table", "");
            el.replaceChildren(table);
        }
    }
    const tbody = table.tBodies[0] || table.appendChild(doc.createElement("tbody"));
    const rows = block ? block.rows : [];
    const useHeader = el.hasAttribute("data-range-header") && rows.length > 0;
    const bodyRows = useHeader ? rows.slice(1) : rows;
    if (el.hasAttribute("data-range-header")) {
        const thead = table.tHead || table.createTHead();
        thead.replaceChildren();
        if (useHeader) {
            const tr = doc.createElement("tr");
            for (const value of rows[0]) {
                const th = doc.createElement("th");
                setCellElement(th, value);
                tr.append(th);
            }
            thead.append(tr);
        }
    }
    tbody.replaceChildren();
    if (!block) {
        const td = doc.createElement("td");
        td.textContent = "#NAME?";
        td.setAttribute("data-state", "missing");
        const tr = doc.createElement("tr");
        tr.append(td);
        tbody.append(tr);
    }
    for (const rowValues of bodyRows) {
        const tr = doc.createElement("tr");
        for (const value of rowValues) {
            const td = doc.createElement("td");
            setCellElement(td, value);
            tr.append(td);
        }
        tbody.append(tr);
    }
    el.setAttribute("data-state", !block ? "missing" : rows.length ? "ok" : "empty");
    if (block && block.truncated) {
        el.setAttribute("data-truncated", "true");
    } else {
        el.removeAttribute("data-truncated");
    }
    if (block) {
        el.removeAttribute("title");
    } else {
        el.setAttribute("title", `${name}: no ${RANGE_SHEET_PREFIX}${name} sheet`);
    }
}

/**
 * Remplit les éléments [data-range] ; un bloc inchangé n'est pas reconstruit.
 *
 * @param {Document} doc
 * @param {object} model
 */
export function applyRanges(doc, model) {
    for (const el of doc.querySelectorAll("[data-range]")) {
        const name = (el.getAttribute("data-range") || "").trim();
        const block = getRangeBlock(model, name);
        const signature = JSON.stringify([block, el.hasAttribute("data-range-header")]);
        if (lastSignatures.get(el) === signature) {
            continue;
        }
        lastSignatures.set(el, signature);
        renderBlock(el, name, block);
    }
}

/**
 * Remplit les éléments [data-cell] ; la valeur est toujours posée comme du texte. Une valeur
 * numérique est aussi exposée en variable CSS --cell-value (nombre brut) : la page peut piloter
 * une largeur ou une hauteur sans script, par ex. height: calc(var(--cell-value) * 1%).
 *
 * @param {Document} doc
 * @param {Map<string, {text: string, state: string, title: string, number: number|null}>} values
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
