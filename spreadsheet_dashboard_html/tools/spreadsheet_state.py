# @author: Armand Polmard (contact@arpol.fr)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Lecture d'un tableur o-spreadsheet et contrôle des changements demandés.

Les changements enregistrés sont rejoués tels quels dans le navigateur de chaque lecteur,
sans nouveau contrôle : une commande qui vise une feuille absente empêcherait tout le monde
d'ouvrir le tableau de bord. D'où le suivi minimal de ce qui existe.
"""

import re

MAPPING_SHEET = "_HTML"
RANGE_PREFIX = "_HTML_"
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
DEFAULT_COLS = 26
DEFAULT_ROWS = 100

# Commandes acceptées et champs obligatoires de chacune.
COMMANDS = {
    "UPDATE_CELL": ("sheetId", "col", "row"),
    "CLEAR_CELL": ("sheetId", "col", "row"),
    "SET_FORMATTING": ("sheetId", "target"),
    "CREATE_SHEET": ("sheetId", "name", "position"),
    "RENAME_SHEET": ("sheetId", "name"),
    "DELETE_SHEET": ("sheetId",),
    "ADD_COLUMNS_ROWS": ("sheetId", "dimension", "position", "base", "quantity"),
    "REMOVE_COLUMNS_ROWS": ("sheetId", "dimension", "elements"),
    "CREATE_CHART": ("sheetId", "id", "position", "size", "definition"),
    "UPDATE_CHART": ("sheetId", "id", "definition"),
    "DELETE_FIGURE": ("sheetId", "id"),
    "ADD_PIVOT": ("pivotId", "pivot"),
    "UPDATE_PIVOT": ("pivotId", "pivot"),
    "UPDATE_ODOO_PIVOT_DOMAIN": ("pivotId", "domain"),
    "UPDATE_ODOO_LIST_DOMAIN": ("listId", "domain"),
    "ADD_GLOBAL_FILTER": ("filter",),
    "EDIT_GLOBAL_FILTER": ("filter",),
    "REMOVE_GLOBAL_FILTER": ("id",),
}
SHAPES = {
    "sheetId": str,
    "pivotId": str,
    "listId": str,
    "id": str,
    "name": str,
    "position": (str, int, dict),
    "dimension": str,
    "elements": list,
    "target": list,
    "domain": list,
    "size": dict,
    "definition": dict,
    "pivot": dict,
    "filter": dict,
    "col": int,
    "row": int,
    "base": int,
    "quantity": int,
}


class SpreadsheetError(ValueError):
    pass


def to_xc(col, row):
    """Référence de cellule : (0, 0) -> A1."""
    letters = ""
    col += 1
    while col:
        col, rest = divmod(col - 1, 26)
        letters = chr(65 + rest) + letters
    return "%s%s" % (letters, row + 1)


def active_revisions(revisions):
    """Révisions en vigueur, une fois retirées celles qui ont été annulées."""
    undone = set()
    for revision in revisions:
        if revision.get("type") == "REVISION_UNDONE":
            undone.add(revision.get("undoneRevisionId"))
        elif revision.get("type") == "REVISION_REDONE":
            undone.discard(revision.get("redoneRevisionId"))
    return [
        revision
        for revision in revisions
        if revision.get("type") == "REMOTE_REVISION"
        and revision.get("nextRevisionId") not in undone
    ]


class SpreadsheetState:
    """Feuilles, contenu des cellules, tableaux croisés, extractions et filtres existants."""

    def __init__(self, data, revisions=()):
        self.sheets = {
            sheet["id"]: {
                "name": sheet.get("name"),
                "COL": sheet.get("colNumber") or DEFAULT_COLS,
                "ROW": sheet.get("rowNumber") or DEFAULT_ROWS,
            }
            for sheet in data.get("sheets", [])
        }
        self.cells = {
            sheet["id"]: {
                xc: (cell or {}).get("content", "")
                for xc, cell in (sheet.get("cells") or {}).items()
            }
            for sheet in data.get("sheets", [])
        }
        self.charts = {
            figure["id"]: sheet["id"]
            for sheet in data.get("sheets", [])
            for figure in sheet.get("figures") or []
        }
        self.pivots = set(data.get("pivots") or {})
        self.lists = set(data.get("lists") or {})
        self.filters = {item["id"]: item.get("label") for item in data.get("globalFilters") or []}
        for revision in active_revisions(revisions):
            for command in revision.get("commands", []):
                self.apply(command)

    def apply(self, command):
        kind = command.get("type")
        sheet_id = command.get("sheetId")
        if kind == "CREATE_SHEET":
            self.sheets[sheet_id] = {
                "name": command.get("name"),
                "COL": command.get("cols") or DEFAULT_COLS,
                "ROW": command.get("rows") or DEFAULT_ROWS,
            }
            self.cells[sheet_id] = {}
        elif kind == "DUPLICATE_SHEET" and sheet_id in self.sheets:
            target = command.get("sheetIdTo")
            self.sheets[target] = dict(self.sheets[sheet_id], name=command.get("sheetNameTo"))
            self.cells[target] = dict(self.cells.get(sheet_id, {}))
        elif kind == "RENAME_SHEET" and sheet_id in self.sheets:
            self.sheets[sheet_id]["name"] = command.get("name")
        elif kind == "DELETE_SHEET":
            self.sheets.pop(sheet_id, None)
            self.cells.pop(sheet_id, None)
            self.charts = {k: v for k, v in self.charts.items() if v != sheet_id}
        elif kind == "UPDATE_CELL" and sheet_id in self.sheets:
            xc = to_xc(command["col"], command["row"])
            content = command.get("content")
            if content:
                self.cells[sheet_id][xc] = content
            elif "content" in command:
                self.cells[sheet_id].pop(xc, None)
        elif kind == "CLEAR_CELL" and sheet_id in self.sheets:
            self.cells[sheet_id].pop(to_xc(command["col"], command["row"]), None)
        elif kind == "ADD_COLUMNS_ROWS" and sheet_id in self.sheets:
            self.sheets[sheet_id][command["dimension"]] += command["quantity"]
        elif kind == "REMOVE_COLUMNS_ROWS" and sheet_id in self.sheets:
            self.sheets[sheet_id][command["dimension"]] -= len(command["elements"])
        elif kind == "CREATE_CHART":
            self.charts[command.get("id")] = sheet_id
        elif kind == "CREATE_FIGURE":
            self.charts[(command.get("figure") or {}).get("id")] = sheet_id
        elif kind == "DELETE_FIGURE":
            self.charts.pop(command.get("id"), None)
        elif kind == "ADD_PIVOT":
            self.pivots.add(command.get("pivotId"))
        elif kind == "DUPLICATE_PIVOT":
            self.pivots.add(command.get("newPivotId"))
        elif kind == "REMOVE_PIVOT":
            self.pivots.discard(command.get("pivotId"))
        elif kind == "INSERT_ODOO_LIST":
            self.lists.add(command.get("id"))
        elif kind == "DUPLICATE_ODOO_LIST":
            self.lists.add(command.get("newListId"))
        elif kind == "REMOVE_ODOO_LIST":
            self.lists.discard(command.get("listId"))
        elif kind in ("ADD_GLOBAL_FILTER", "EDIT_GLOBAL_FILTER"):
            item = command.get("filter") or {}
            self.filters[item.get("id")] = item.get("label")
        elif kind == "REMOVE_GLOBAL_FILTER":
            self.filters.pop(command.get("id"), None)

    # ------------------------------------------------------------------
    # Ce que la page peut désigner
    # ------------------------------------------------------------------
    def mapping(self):
        """Feuille _HTML : ({nom: formule}, défauts trouvés)."""
        sheet_id = next((k for k, v in self.sheets.items() if v["name"] == MAPPING_SHEET), None)
        if sheet_id is None:
            return {}, ["The spreadsheet has no '%s' sheet." % MAPPING_SHEET]
        cells = self.cells.get(sheet_id, {})
        rows = sorted({int(m.group(1)) for m in (re.match(r"^A(\d+)$", xc) for xc in cells) if m})
        entries, found = {}, []
        for row in rows:
            name = (cells.get("A%s" % row) or "").strip()
            content = (cells.get("B%s" % row) or "").strip()
            if not name:
                continue
            where = "%s row %s ('%s')" % (MAPPING_SHEET, row, name)
            if not NAME.match(name):
                found.append("%s: use lowercase letters, digits and _ only." % where)
            if name in entries:
                found.append("%s: duplicate name." % where)
            if not content.startswith("="):
                found.append("%s: column B must be a formula, not typed data." % where)
            entries[name] = content
        return entries, found

    def range_names(self):
        """Plages disponibles : suffixes des feuilles _HTML_<nom>."""
        return {
            sheet["name"].removeprefix(RANGE_PREFIX)
            for sheet in self.sheets.values()
            if (sheet["name"] or "").startswith(RANGE_PREFIX)
        }

    def page_mismatches(self, value_names, range_names):
        """Emplacements de la page sans feuille ou ligne correspondante."""
        found = []
        entries, mapping_found = self.mapping()
        has_mapping = any(v["name"] == MAPPING_SHEET for v in self.sheets.values())
        if value_names and not has_mapping:
            found += mapping_found
        for name in sorted(value_names if has_mapping else ()):
            if name not in entries:
                found.append(
                    "data-cell='%s' is not listed in column A of the %s sheet."
                    % (name, MAPPING_SHEET)
                )
        available = self.range_names()
        for name in sorted(range_names):
            if name not in available:
                found.append("data-range='%s' has no '%s%s' sheet." % (name, RANGE_PREFIX, name))
        return found

    def mapping_issues(self):
        """Défauts de la feuille _HTML et des feuilles de plage (si elles existent)."""
        found = []
        if any(v["name"] == MAPPING_SHEET for v in self.sheets.values()):
            found += self.mapping()[1]
        for name in self.range_names():
            if not NAME.match(name):
                found.append(
                    "Sheet '%s%s': the name after %s must use lowercase letters, "
                    "digits and _ only." % (RANGE_PREFIX, name, RANGE_PREFIX)
                )
        return found

    # ------------------------------------------------------------------
    def check_and_apply(self, commands):
        """Vérifie chaque commande dans l'ordre, en tenant compte des précédentes."""
        for index, command in enumerate(commands):
            try:
                self._check(command)
            except SpreadsheetError as error:
                raise SpreadsheetError("Command %s: %s" % (index + 1, error)) from error
            self.apply(command)

    def _check(self, command):
        kind = command.get("type") if isinstance(command, dict) else None
        if kind not in COMMANDS:
            raise SpreadsheetError(
                "'%s' is not allowed. Allowed commands: %s." % (kind, ", ".join(sorted(COMMANDS)))
            )
        for key in COMMANDS[kind]:
            value = command.get(key)
            if not isinstance(value, SHAPES[key]) or isinstance(value, bool):
                raise SpreadsheetError("%s: '%s' is missing or invalid." % (kind, key))
        self._check_sheet(kind, command)
        self._check_targets(kind, command)
        for issue in pivot_issues(command.get("pivot") or {}):
            raise SpreadsheetError(issue)

    def _check_sheet(self, kind, command):
        sheet_id = command.get("sheetId")
        if sheet_id is None:
            return
        names = {
            (sheet["name"] or "").lower() for key, sheet in self.sheets.items() if key != sheet_id
        }
        if kind in ("CREATE_SHEET", "RENAME_SHEET") and command["name"].lower() in names:
            raise SpreadsheetError("sheet '%s' already exists." % command["name"])
        if kind == "CREATE_SHEET":
            if sheet_id in self.sheets:
                raise SpreadsheetError("sheet id '%s' already exists." % sheet_id)
            if not isinstance(command["position"], int) or not (
                0 <= command["position"] <= len(self.sheets)
            ):
                raise SpreadsheetError("'position' is out of range.")
            return
        sheet = self.sheets.get(sheet_id)
        if not sheet:
            raise SpreadsheetError("unknown sheet id '%s'." % sheet_id)
        if kind == "DELETE_SHEET" and len(self.sheets) == 1:
            raise SpreadsheetError("the last sheet cannot be deleted.")
        if "col" in COMMANDS[kind] and not (
            0 <= command["col"] < sheet["COL"] and 0 <= command["row"] < sheet["ROW"]
        ):
            raise SpreadsheetError(
                "cell outside of sheet '%s' (%s columns, %s rows)."
                % (sheet["name"], sheet["COL"], sheet["ROW"])
            )
        if "dimension" in COMMANDS[kind]:
            self._check_dimension(kind, command, sheet)

    def _check_dimension(self, kind, command, sheet):
        if command["dimension"] not in ("COL", "ROW"):
            raise SpreadsheetError("'dimension' must be COL or ROW.")
        size = sheet[command["dimension"]]
        if kind == "ADD_COLUMNS_ROWS":
            if command["position"] not in ("before", "after"):
                raise SpreadsheetError("'position' must be before or after.")
            if not 0 <= command["base"] < size or command["quantity"] < 1:
                raise SpreadsheetError("'base' or 'quantity' is out of range.")
        else:
            elements = command["elements"]
            valid = all(isinstance(item, int) and 0 <= item < size for item in elements)
            if not elements or not valid or len(set(elements)) >= size:
                raise SpreadsheetError("'elements' is out of range.")

    def _check_targets(self, kind, command):
        for key, known, label in (
            ("pivotId", self.pivots, "pivot"),
            ("listId", self.lists, "list"),
        ):
            if key not in COMMANDS[kind]:
                continue
            exists = command[key] in known
            if kind == "ADD_PIVOT":
                if exists:
                    raise SpreadsheetError("pivot '%s' already exists." % command[key])
            elif not exists:
                raise SpreadsheetError("unknown %s '%s'." % (label, command[key]))
        if kind == "CREATE_CHART":
            if command["id"] in self.charts:
                raise SpreadsheetError("chart '%s' already exists." % command["id"])
        elif kind in ("UPDATE_CHART", "DELETE_FIGURE"):
            if command["id"] not in self.charts:
                raise SpreadsheetError("unknown chart '%s'." % command["id"])
        elif kind == "REMOVE_GLOBAL_FILTER":
            if command["id"] not in self.filters:
                raise SpreadsheetError("unknown filter '%s'." % command["id"])
        elif kind in ("ADD_GLOBAL_FILTER", "EDIT_GLOBAL_FILTER"):
            self._check_filter(kind, command["filter"])

    def _check_filter(self, kind, item):
        if not all(isinstance(item.get(key), str) for key in ("id", "type", "label")):
            raise SpreadsheetError("'filter' needs an id, a type and a label.")
        exists = item["id"] in self.filters
        if exists != (kind == "EDIT_GLOBAL_FILTER"):
            raise SpreadsheetError(
                "filter '%s' %s." % (item["id"], "already exists" if exists else "is unknown")
            )
        labels = {v for k, v in self.filters.items() if k != item["id"]}
        if item["label"] in labels:
            raise SpreadsheetError("filter '%s' already exists." % item["label"])


# ----------------------------------------------------------------------
def structure_issues(data):
    """Défauts qui empêcheraient le tableur de s'ouvrir."""
    sheets = data.get("sheets")
    if not isinstance(sheets, list) or not sheets:
        return ["'sheets' must be a non-empty list."]
    found = []
    ids, names, charts = [], [], []
    for sheet in sheets:
        if not isinstance(sheet, dict) or not all(
            isinstance(sheet.get(key), str) and sheet[key] for key in ("id", "name")
        ):
            return ["Every sheet needs an id and a name."]
        ids.append(sheet["id"])
        names.append(sheet["name"].lower())
        cells = sheet.get("cells", {})
        if not isinstance(cells, dict) or not all(
            isinstance(cell, dict) and isinstance(cell.get("content", ""), str)
            for cell in cells.values()
        ):
            found.append('Sheet \'%s\': each cell must look like {"content": "…"}.' % sheet["name"])
        for figure in sheet.get("figures") or []:
            if not isinstance(figure, dict) or not isinstance(figure.get("data"), dict):
                found.append("Sheet '%s': invalid figure." % sheet["name"])
                continue
            charts.append(figure.get("id"))
    for label, values in (("sheet ids", ids), ("sheet names", names), ("charts", charts)):
        if len(set(values)) != len(values):
            found.append("Duplicate %s." % label)
    for key in ("pivots", "lists"):
        if not isinstance(data.get(key, {}), dict):
            found.append("'%s' must be an object." % key)
    if not isinstance(data.get("globalFilters", []), list):
        found.append("'globalFilters' must be a list.")
    return found


def pivot_issues(pivot):
    """Tri sur une mesure absente : Odoo l'ignore sans prévenir."""
    measure = (pivot.get("sortedColumn") or {}).get("measure")
    fields = {
        item.get("fieldName") for item in pivot.get("measures") or [] if isinstance(item, dict)
    }
    if measure and measure not in fields:
        return [
            "Pivot '%s': 'sortedColumn.measure' must be the field name of a measure (%s), "
            "without aggregator." % (pivot.get("name"), ", ".join(sorted(filter(None, fields))))
        ]
    return []
