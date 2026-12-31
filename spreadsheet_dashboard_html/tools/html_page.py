# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Contrôle d'une page HTML de tableau de bord avant de l'enregistrer.

Sert à renvoyer un message clair à l'assistant. La protection du lecteur ne dépend pas de
ce contrôle : elle vient du cadre isolé et du nettoyage faits à l'affichage.
"""

import re

from lxml import etree, html

VALUE_ATTRIBUTE = "data-cell"
RANGE_ATTRIBUTE = "data-range"
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
FORBIDDEN_TAGS = {
    "applet",
    "audio",
    "base",
    "button",
    "embed",
    "form",
    "frame",
    "frameset",
    "iframe",
    "input",
    "link",
    "object",
    "script",
    "select",
    "source",
    "textarea",
    "track",
    "video",
}
URL_ATTRIBUTES = {
    "src",
    "srcset",
    "href",
    "xlink:href",
    "poster",
    "background",
    "action",
    "formaction",
    "data",
}
LOCAL_URL = re.compile(r"^\s*(#|data:image/)", re.IGNORECASE)
CSS_URL = re.compile(r"url\(\s*['\"]?\s*(?!#|data:image/)", re.IGNORECASE)
CSS_IMPORT = re.compile(r"@import", re.IGNORECASE)


def parse(page):
    try:
        return html.document_fromstring(page)
    except (etree.ParserError, ValueError):
        return None


def placeholders(page):
    """Emplacements de la page : (noms des valeurs, noms des plages)."""
    root = parse(page)
    if root is None:
        return set(), set()

    def names(attribute):
        return {
            (element.get(attribute) or "").strip() for element in root.xpath("//*[@%s]" % attribute)
        }

    return names(VALUE_ATTRIBUTE), names(RANGE_ATTRIBUTE)


def _css_is_external(css):
    return bool(CSS_URL.search(css) or CSS_IMPORT.search(css))


def issues(page):
    """Ce qui est interdit dans la page, sous forme de phrases (anglais)."""
    root = parse(page)
    if root is None:
        return ["The page is empty or is not valid HTML."]
    found = []
    for element in root.iter(etree.Element):
        tag = str(element.tag).lower()
        if tag in FORBIDDEN_TAGS:
            found.append("<%s> is not allowed." % tag)
        if tag == "meta" and element.get("http-equiv"):
            found.append("<meta http-equiv> is not allowed.")
        if tag == "style" and _css_is_external(element.text or ""):
            found.append("<style> loads an external resource.")
        for name, value in element.attrib.items():
            name = name.lower()
            if name.startswith("on"):
                found.append("Attribute '%s' on <%s> is not allowed." % (name, tag))
            elif name in URL_ATTRIBUTES and not LOCAL_URL.match(value or ""):
                found.append(
                    "Attribute '%s' on <%s> loads an external resource or a link: "
                    "only '#anchor' and 'data:image/...' are allowed." % (name, tag)
                )
            elif name == "style" and _css_is_external(value or ""):
                found.append("Style of <%s> loads an external resource." % tag)
            elif name == VALUE_ATTRIBUTE:
                found += _value_issues(element, tag, value)
            elif name == RANGE_ATTRIBUTE:
                found += _range_issues(value)
    return list(dict.fromkeys(found))


def _value_issues(element, tag, value):
    found = []
    if not NAME.match((value or "").strip()):
        found.append(
            "data-cell='%s' on <%s>: use lowercase letters, digits and _ only." % (value, tag)
        )
    if (element.text_content() or "").strip():
        found.append("Element data-cell='%s' must be empty: Odoo fills it." % value)
    return found


def _range_issues(value):
    if not NAME.match((value or "").strip()):
        return ["data-range='%s': use lowercase letters, digits and _ only." % value]
    return []
