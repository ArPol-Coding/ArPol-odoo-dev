import { describe, expect, test } from "@odoo/hoot";
import {
    CONTENT_SECURITY_POLICY,
    buildDashboardSrcdoc,
    sanitizeDashboardDocument,
} from "@spreadsheet_dashboard_html/shared/html_sanitizer";

describe.current.tags("headless", "spreadsheet_dashboard_html");

function bodyOf(html) {
    return sanitizeDashboardDocument(html).body;
}

test("scripts, frames and forms are removed", () => {
    const body = bodyOf(
        `<p>ok</p><script>alert(1)</script><iframe src="https://x.test"></iframe>` +
            `<form action="https://x.test"><input name="a"></form><object data="x"></object>`
    );
    expect(body.innerHTML).toBe("<p>ok</p>");
});

test("event handlers and javascript urls are removed", () => {
    const body = bodyOf(`<img src="x" onerror="alert(1)"><a href="javascript:alert(1)">go</a>`);
    expect(body.querySelector("img").hasAttribute("onerror")).toBe(false);
    expect(body.querySelector("img").hasAttribute("src")).toBe(false);
    expect(body.querySelector("a").hasAttribute("href")).toBe(false);
});

test("only data images and internal anchors keep their url", () => {
    const body = bodyOf(
        `<img id="a" src="data:image/png;base64,AAAA"><img id="b" src="https://x.test/a.png">` +
            `<a id="c" href="#top">top</a><a id="d" href="https://x.test">out</a>`
    );
    expect(body.querySelector("#a").hasAttribute("src")).toBe(true);
    expect(body.querySelector("#b").hasAttribute("src")).toBe(false);
    expect(body.querySelector("#c").getAttribute("href")).toBe("#top");
    expect(body.querySelector("#d").hasAttribute("href")).toBe(false);
});

test("data-cell attributes and inline svg are kept", () => {
    const body = bodyOf(
        `<strong data-cell="total"></strong><svg width="10" height="10"><rect width="5" height="5"/></svg>`
    );
    expect(body.querySelector("[data-cell]").getAttribute("data-cell")).toBe("total");
    expect(body.querySelector("svg rect")).not.toBe(null);
});

test("data-range attributes are kept", () => {
    const body = bodyOf(`<table data-range="top" data-range-header></table>`);
    expect(body.querySelector("table").getAttribute("data-range")).toBe("top");
    expect(body.querySelector("table").hasAttribute("data-range-header")).toBe(true);
});

test("srcdoc carries the policy, the head styles and the page", () => {
    const srcdoc = buildDashboardSrcdoc(
        `<style>.a{color:red}</style><meta http-equiv="refresh" content="0;url=https://x.test"><p class="a">hi</p>`
    );
    expect(srcdoc).toInclude(CONTENT_SECURITY_POLICY);
    expect(srcdoc).toInclude(".a{color:red}");
    expect(srcdoc).toInclude('<p class="a">hi</p>');
    expect(srcdoc).not.toInclude("refresh");
});
