import { describe, expect, test } from "@odoo/hoot";
import { Model } from "@odoo/o-spreadsheet";
import { applyCellValues, getCellValues } from "@spreadsheet_dashboard_html/shared/cell_values";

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
