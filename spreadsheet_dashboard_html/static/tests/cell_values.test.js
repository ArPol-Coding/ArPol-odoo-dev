import { describe, expect, test } from "@odoo/hoot";
import { Model } from "@odoo/o-spreadsheet";
import {
    MAX_RANGE_ROWS,
    applyCellValues,
    applyRanges,
    getCellValues,
    getRangeBlock,
} from "@spreadsheet_dashboard_html/shared/cell_values";

describe.current.tags("headless", "spreadsheet_dashboard_html");

function createModel(mappingCells) {
    return new Model({
        version: 21,
        sheets: [
            {
                id: "s1",
                name: "Data",
                cells: { A1: { content: "5" }, A2: { content: "=1/0" } },
            },
            { id: "s2", name: "_HTML", cells: mappingCells },
        ],
    });
}

test("values are read from the _HTML sheet, formatted as displayed", () => {
    const model = createModel({
        A1: { content: "five" },
        B1: { content: "=Data!A1" },
        A2: { content: " twice " },
        B2: { content: "=Data!A1*2" },
    });
    const values = getCellValues(model);
    expect(values.get("five").text).toBe("5");
    expect(values.get("twice").text).toBe("10");
    expect(values.get("five").state).toBe("ok");
});

test("an error in the spreadsheet is never shown as a value", () => {
    const model = createModel({ A1: { content: "bad" }, B1: { content: "=Data!A2" } });
    const value = getCellValues(model).get("bad");
    expect(value.state).toBe("error");
    expect(value.text).toBe("#ERROR");
});

test("no _HTML sheet gives no value", () => {
    const model = new Model({ version: 21, sheets: [{ id: "s1", name: "Data" }] });
    expect(getCellValues(model).size).toBe(0);
});

test("the first row wins when a name is repeated", () => {
    const model = createModel({
        A1: { content: "x" },
        B1: { content: "1" },
        A2: { content: "x" },
        B2: { content: "2" },
    });
    expect(getCellValues(model).get("x").text).toBe("1");
});

test("applyCellValues sets text only and flags unknown names", () => {
    const model = createModel({ A1: { content: "total" }, B1: { content: "=Data!A1" } });
    const doc = new DOMParser().parseFromString(
        `<b data-cell="total">old</b><i data-cell="nope"></i>`,
        "text/html"
    );
    applyCellValues(doc, getCellValues(model));
    expect(doc.querySelector("[data-cell=total]").textContent).toBe("5");
    expect(doc.querySelector("[data-cell=nope]").textContent).toBe("#NAME?");
    expect(doc.querySelector("[data-cell=nope]").getAttribute("data-state")).toBe("missing");
});

test("a value containing markup stays text", () => {
    const model = createModel({
        A1: { content: "t" },
        B1: { content: '="<img src=x onerror=alert(1)>"' },
    });
    const doc = new DOMParser().parseFromString(`<b data-cell="t"></b>`, "text/html");
    applyCellValues(doc, getCellValues(model));
    expect(doc.querySelector("b").children.length).toBe(0);
    expect(doc.querySelector("b").textContent).toBe("<img src=x onerror=alert(1)>");
});

test("a numeric value is exposed as the --cell-value CSS variable", () => {
    const model = createModel({
        A1: { content: "n" },
        B1: { content: "=Data!A1*2" },
        A2: { content: "t" },
        B2: { content: "text" },
    });
    const doc = new DOMParser().parseFromString(
        `<i data-cell="n"></i><i data-cell="t" style="--cell-value: 9"></i>`,
        "text/html"
    );
    applyCellValues(doc, getCellValues(model));
    expect(doc.querySelector("[data-cell=n]").style.getPropertyValue("--cell-value")).toBe("10");
    expect(doc.querySelector("[data-cell=t]").style.getPropertyValue("--cell-value")).toBe("");
});

function createRangeModel(rangeCells, rangeName = "_HTML_top") {
    return new Model({
        version: 21,
        sheets: [
            {
                id: "s1",
                name: "Data",
                cells: {
                    A1: { content: "Client" },
                    B1: { content: "Total" },
                    A2: { content: "Acme" },
                    B2: { content: "10" },
                    A3: { content: "Zed" },
                    B3: { content: "2.5" },
                    A4: { content: "<b>x</b>" },
                    B4: { content: "=1/0" },
                },
            },
            { id: "s2", name: rangeName, rowNumber: MAX_RANGE_ROWS + 10, cells: rangeCells },
        ],
    });
}

function parse(html) {
    return new DOMParser().parseFromString(html, "text/html");
}

test("a range is the filled area of its own sheet, spread formulas included", () => {
    const model = createRangeModel({ A1: { content: "=Data!A1:B4" } });
    const block = getRangeBlock(model, "top");
    expect(block.rows.length).toBe(4);
    expect(block.rows[0].map((c) => c.text)).toEqual(["Client", "Total"]);
    expect(block.rows[1][1].number).toBe(10);
    expect(block.rows[3][1].state).toBe("error");
    expect(block.truncated).toBe(false);
});

test("empty trailing rows and columns of the range sheet are dropped", () => {
    const model = createRangeModel({ A1: { content: "a" }, B2: { content: "b" } });
    const block = getRangeBlock(model, "top");
    expect(block.rows.length).toBe(2);
    expect(block.rows[0].length).toBe(2);
});

test("an unknown range gives null", () => {
    const model = createRangeModel({});
    expect(getRangeBlock(model, "nope")).toBe(null);
});

test("a range fills the tbody of a table and keeps its thead", () => {
    const model = createRangeModel({ A1: { content: "=Data!A2:B3" } });
    const doc = parse(
        `<table data-range="top"><thead><tr><th>Name</th><th>Sum</th></tr></thead><tbody><tr><td>old</td></tr></tbody></table>`
    );
    applyRanges(doc, model);
    expect(doc.querySelectorAll("thead th").length).toBe(2);
    expect(doc.querySelectorAll("tbody tr").length).toBe(2);
    expect(doc.querySelector("tbody td").textContent).toBe("Acme");
    const total = doc.querySelectorAll("tbody tr")[0].children[1];
    expect(total.getAttribute("data-type")).toBe("number");
    expect(total.style.getPropertyValue("--cell-value")).toBe("10");
    expect(doc.querySelector("table").getAttribute("data-state")).toBe("ok");
});

test("data-range-header turns the first row into the header", () => {
    const model = createRangeModel({ A1: { content: "=Data!A1:B3" } });
    const doc = parse(`<table data-range="top" data-range-header></table>`);
    applyRanges(doc, model);
    expect(doc.querySelectorAll("thead th").length).toBe(2);
    expect(doc.querySelector("thead th").textContent).toBe("Client");
    expect(doc.querySelectorAll("tbody tr").length).toBe(2);
});

test("a range on another element builds a table once", () => {
    const model = createRangeModel({ A1: { content: "=Data!A2:B3" } });
    const doc = parse(`<div data-range="top">placeholder</div>`);
    applyRanges(doc, model);
    applyRanges(doc, model);
    expect(doc.querySelectorAll("div > table[data-range-table]").length).toBe(1);
    expect(doc.querySelectorAll("tr").length).toBe(2);
});

test("range values are text, an error is flagged, a missing sheet is shown", () => {
    const model = createRangeModel({ A1: { content: "=Data!A4:B4" } });
    const doc = parse(`<table data-range="top"></table><table data-range="nope"></table>`);
    applyRanges(doc, model);
    const cells = doc.querySelectorAll("table[data-range=top] td");
    expect(cells[0].textContent).toBe("<b>x</b>");
    expect(cells[0].children.length).toBe(0);
    expect(cells[1].getAttribute("data-state")).toBe("error");
    expect(doc.querySelector("table[data-range=nope]").getAttribute("data-state")).toBe("missing");
    expect(doc.querySelector("table[data-range=nope] td").textContent).toBe("#NAME?");
});

test("a range follows the spreadsheet when it changes", () => {
    const model = createRangeModel({ A1: { content: "=Data!A2:B3" } });
    const doc = parse(`<table data-range="top"></table>`);
    applyRanges(doc, model);
    expect(doc.querySelectorAll("tr").length).toBe(2);
    model.dispatch("UPDATE_CELL", { sheetId: "s2", col: 0, row: 0, content: "=Data!A2:B2" });
    applyRanges(doc, model);
    expect(doc.querySelectorAll("tr").length).toBe(1);
});

test("a huge sheet is cut at the row limit", () => {
    const cells = {};
    cells[`A${MAX_RANGE_ROWS + 5}`] = { content: "far" };
    cells[`A${MAX_RANGE_ROWS}`] = { content: "last" };
    const block = getRangeBlock(createRangeModel(cells), "top");
    expect(block.rows.length).toBe(MAX_RANGE_ROWS);
    expect(block.truncated).toBe(true);
});
