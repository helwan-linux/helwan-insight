from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QComboBox, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QPushButton,
                             QScrollArea, QVBoxLayout, QWidget, QGroupBox, QMessageBox)

from core.data_handler import is_num, is_texty
from core.describe import describe_op
from ui.common import FormDialog, label, make_card
from utils.i18n import tr

FILTER_OPS = ["==", "!=", ">", ">=", "<", "<=", "contains", "startswith", "endswith", "in", "isnull", "notnull"]


class FilterDialog(FormDialog):
    """Row filter with up to 4 conditions."""

    def __init__(self, parent, columns):
        fields = [{"key": "mode", "label": tr("f_filter_mode"), "kind": "combo",
                   "items": [(tr("filter_keep"), "keep"), (tr("filter_drop"), "drop")]},
                  {"key": "logic", "label": tr("f_logic"), "kind": "combo", "items": [(tr("logic_and"), "and"), (tr("logic_or"), "or")]}]
        for i in range(4):
            vis = (lambda vals, i=i: i == 0 or bool(vals.get(f"col{i - 1}")) and vals.get(f"col{i - 1}") != "")
            fields += [
                {"key": f"col{i}", "label": tr("f_condition", n=i + 1), "kind": "combo",
                 "items": ([("—", "")] if i else []) + [(c, c) for c in columns], "visible": vis},
                {"key": f"op{i}", "label": "", "kind": "combo", "items": [(tr("flt_" + o), o) for o in FILTER_OPS],
                 "visible": (lambda vals, i=i, vis=vis: vis(vals) and bool(vals.get(f"col{i}")))},
                {"key": f"val{i}", "label": "", "kind": "text", "placeholder": tr("ph_value"),
                 "visible": (lambda vals, i=i, vis=vis: vis(vals) and bool(vals.get(f"col{i}")) and vals.get(f"op{i}") not in ("isnull", "notnull"))}]
        super().__init__(parent, tr("dlg_filter"), fields, tr("filter_help"))

    def conditions(self):
        v, out = self.values(), []
        for i in range(4):
            if v.get(f"col{i}"):
                out.append([v[f"col{i}"], v[f"op{i}"], v[f"val{i}"]])
        return out


class CleanPage(QScrollArea):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setWidgetResizable(True)
        body = QWidget()
        self.setWidget(body)
        outer = QHBoxLayout(body)
        outer.setContentsMargins(0, 0, 6, 0)
        outer.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(14)
        left.addWidget(label(tr("nav_clean"), "h1"))
        left.addWidget(label(tr("clean_help"), "muted", wrap=True))
        tools = [("🩹", "act_fill_missing", "tool_fill_text", lambda: self.fill_missing()),
                 ("🕳️", "act_drop_missing", "tool_drop_missing_text", lambda: self.drop_missing()),
                 ("👯", "act_duplicates", "tool_dup_text", lambda: self.duplicates()),
                 ("🔁", "act_change_type", "tool_type_text", lambda: self.change_type()),
                 ("✏️", "act_rename", "tool_rename_text", lambda: self.rename()),
                 ("🗑", "act_drop_column", "tool_drop_cols_text", lambda: self.drop_columns()),
                 ("🎯", "act_outliers", "tool_outliers_text", lambda: self.outliers()),
                 ("📏", "act_scale", "tool_scale_text", lambda: self.scale()),
                 ("🔢", "act_encode", "tool_encode_text", lambda: self.encode()),
                 ("🔍", "act_filter", "tool_filter_text", lambda: self.filter_rows()),
                 ("↕️", "act_sort", "tool_sort_text", lambda: self.sort()),
                 ("🔤", "act_text", "tool_text_text", lambda: self.text_cleanup()),
                 ("➕", "act_computed", "tool_computed_text", lambda: self.computed())]
        grid = QGridLayout()
        grid.setSpacing(12)
        for i, (emoji, tk, dk, fn) in enumerate(tools):
            c = make_card("toolcard")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(4)
            top = QHBoxLayout()
            top.addWidget(label(emoji, "emoji"))
            top.addWidget(label(tr(tk), "h2"), 1)
            cl.addLayout(top)
            cl.addWidget(label(tr(dk), "muted", wrap=True), 1)
            b = QPushButton(tr("btn_open_tool"))
            b.setObjectName("tool")
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            cl.addWidget(b)
            grid.addWidget(c, i // 2, i % 2)
        left.addLayout(grid)
        left.addStretch()
        outer.addLayout(left, 3)

        side = QVBoxLayout()
        box = QGroupBox(tr("grp_history"))
        bl = QVBoxLayout(box)
        self.history = QListWidget()
        self.history.setMinimumHeight(280)
        bl.addWidget(self.history)
        self.hist_empty = label(tr("history_empty"), "muted", wrap=True)
        bl.addWidget(self.hist_empty)
        row = QHBoxLayout()
        self.undo_btn = QPushButton("↶  " + tr("btn_undo"))
        self.redo_btn = QPushButton("↷  " + tr("btn_redo"))
        self.undo_btn.clicked.connect(win.undo)
        self.redo_btn.clicked.connect(win.redo)
        row.addWidget(self.undo_btn)
        row.addWidget(self.redo_btn)
        bl.addLayout(row)
        self.reset_btn = QPushButton("⟲  " + tr("act_reset"))
        self.reset_btn.setObjectName("danger")
        self.reset_btn.clicked.connect(self.reset_all)
        bl.addWidget(self.reset_btn)
        side.addWidget(box)
        side.addStretch()
        outer.addLayout(side, 2)

    # ------------------------------------------------------------------ refresh
    def refresh(self):
        dh = self.win.dh
        self.history.clear()
        log = dh.log if dh else []
        for i, op in enumerate(log, 1):
            self.history.addItem(f"{i}.  {describe_op(op, tr)}")
        self.hist_empty.setVisible(not log)
        self.history.setVisible(bool(log))
        self.undo_btn.setEnabled(bool(dh and dh.can_undo))
        self.redo_btn.setEnabled(bool(dh and dh.can_redo))
        self.reset_btn.setEnabled(bool(log))

    # ------------------------------------------------------------------ helpers
    def _dlg(self, title, fields, help_text=None):
        if not self.win.has_data():
            return None
        d = FormDialog(self.win, title, fields, help_text)
        return d.values() if d.exec_() == QDialog.Accepted else None

    def _cols(self, pred=None):
        df = self.win.df
        return [c for c in df.columns if pred is None or pred(df[c])]

    def _items(self, cols, with_missing=False):
        df = self.win.df
        return [((f"{c}  ({int(df[c].isna().sum())} {tr('missing_short')})" if with_missing else c), c) for c in cols]

    def _need_cols(self, cols, key="err_no_suitable_columns"):
        if not cols:
            self.win.toast(tr(key), "info")
            return False
        return True

    # ------------------------------------------------------------------ operations
    def fill_missing(self, preselect=None):
        if not self.win.has_data():
            return
        cols = self._cols(lambda s: s.isna().any())
        if not self._need_cols(cols, "no_missing_values"):
            return
        strategies = ["mean", "median", "mode", "zero", "ffill", "bfill", "interpolate", "value"]
        v = self._dlg(tr("act_fill_missing"), [
            {"key": "columns", "label": tr("f_columns"), "kind": "multi", "items": self._items(cols, True), "default": preselect or cols},
            {"key": "strategy", "label": tr("f_strategy"), "kind": "combo", "items": [(tr("strat_" + s), s) for s in strategies], "default": "median"},
            {"key": "value", "label": tr("f_fill_value"), "kind": "text", "placeholder": tr("ph_value"), "visible": lambda x: x["strategy"] == "value"}],
            tr("fill_help"))
        if v and v["columns"]:
            self.win.apply_op({"op": "fill_missing", "columns": v["columns"], "strategy": v["strategy"], "value": v["value"]})

    def drop_missing(self):
        if not self.win.has_data():
            return
        v = self._dlg(tr("act_drop_missing"), [
            {"key": "target", "label": tr("f_remove"), "kind": "combo", "items": [(tr("remove_rows"), "rows"), (tr("remove_columns"), "cols")]},
            {"key": "columns", "label": tr("f_columns_optional"), "kind": "multi", "items": self._items(self._cols(lambda s: s.isna().any()), True),
             "visible": lambda x: x["target"] == "rows"},
            {"key": "how", "label": tr("f_how"), "kind": "combo", "items": [(tr("how_any"), "any"), (tr("how_all"), "all")],
             "visible": lambda x: x["target"] == "rows"},
            {"key": "threshold", "label": tr("f_threshold"), "kind": "number", "default": 50, "minimum": 1, "maximum": 100, "decimals": 0,
             "visible": lambda x: x["target"] == "cols"}], tr("drop_missing_help"))
        if not v:
            return
        if v["target"] == "rows":
            self.win.apply_op({"op": "drop_missing", "columns": v["columns"], "how": v["how"]})
        else:
            self.win.apply_op({"op": "drop_missing_cols", "threshold": v["threshold"]})

    def duplicates(self):
        if not self.win.has_data():
            return
        n = int(self.win.df.duplicated().sum())
        v = self._dlg(tr("act_duplicates"), [
            {"key": "subset", "label": tr("f_columns_optional"), "kind": "multi", "items": [(c, c) for c in self._cols()]},
            {"key": "keep", "label": tr("f_keep"), "kind": "combo",
             "items": [(tr("keep_first"), "first"), (tr("keep_last"), "last"), (tr("keep_none"), False)]}],
            tr("dup_help", count=n))
        if v:
            self.win.apply_op({"op": "drop_duplicates", "subset": v["subset"], "keep": v["keep"]})

    def change_type(self, column=None):
        if not self.win.has_data():
            return
        types = ["int", "float", "str", "datetime", "category", "bool"]
        v = self._dlg(tr("act_change_type"), [
            {"key": "column", "label": tr("f_column"), "kind": "combo", "items": [(c, c) for c in self._cols()], "default": column},
            {"key": "to", "label": tr("f_new_type"), "kind": "combo", "items": [(tr("type_" + t), t) for t in types]},
            {"key": "coerce", "label": tr("f_coerce"), "kind": "check", "default": True}], tr("type_help"))
        if v:
            self.win.apply_op({"op": "change_type", "column": v["column"], "to": v["to"], "coerce": v["coerce"]})

    def rename(self, column=None):
        if not self.win.has_data():
            return
        v = self._dlg(tr("act_rename"), [
            {"key": "old", "label": tr("f_column"), "kind": "combo", "items": [(c, c) for c in self._cols()], "default": column},
            {"key": "new", "label": tr("f_new_name"), "kind": "text", "placeholder": tr("ph_new_name")}])
        if v:
            self.win.apply_op({"op": "rename", "old": v["old"], "new": v["new"]})

    def drop_columns(self, preselect=None):
        if not self.win.has_data():
            return
        v = self._dlg(tr("act_drop_column"), [
            {"key": "columns", "label": tr("f_columns"), "kind": "multi", "items": [(c, c) for c in self._cols()], "default": preselect}])
        if v and v["columns"]:
            if self.win.confirm(tr("act_drop_column"), tr("confirm_drop_cols", n=len(v["columns"])), danger=True):
                self.win.apply_op({"op": "drop_columns", "columns": v["columns"]})

    def outliers(self):
        if not self.win.has_data():
            return
        nums = self._cols(is_num)
        if not self._need_cols(nums):
            return
        v = self._dlg(tr("act_outliers"), [
            {"key": "column", "label": tr("f_column"), "kind": "combo", "items": [(c, c) for c in nums]},
            {"key": "rule", "label": tr("f_rule"), "kind": "combo", "items": [(tr("rule_iqr"), "iqr"), (tr("rule_zscore"), "zscore")]},
            {"key": "k", "label": tr("f_k"), "kind": "number", "default": 1.5, "minimum": 0.5, "maximum": 10, "decimals": 1},
            {"key": "action", "label": tr("f_action"), "kind": "combo",
             "items": [(tr("out_remove"), "remove"), (tr("out_clip"), "clip"), (tr("out_median"), "median"), (tr("out_mean"), "mean")], "default": "clip"}],
            tr("outliers_help"))
        if v:
            self.win.apply_op({"op": "outliers", "column": v["column"], "rule": v["rule"], "k": v["k"], "action": v["action"]})

    def scale(self):
        if not self.win.has_data():
            return
        nums = self._cols(is_num)
        if not self._need_cols(nums):
            return
        v = self._dlg(tr("act_scale"), [
            {"key": "columns", "label": tr("f_columns"), "kind": "multi", "items": [(c, c) for c in nums], "default": nums[:1]},
            {"key": "method", "label": tr("f_method"), "kind": "combo",
             "items": [(tr("scale_minmax"), "minmax"), (tr("scale_zscore"), "zscore"), (tr("scale_robust"), "robust")]},
            {"key": "inplace", "label": tr("f_inplace"), "kind": "check", "default": False}], tr("scale_help"))
        if v and v["columns"]:
            self.win.apply_op({"op": "scale", "columns": v["columns"], "method": v["method"], "inplace": v["inplace"]})

    def encode(self):
        if not self.win.has_data():
            return
        cats = self._cols(lambda s: not is_num(s))
        if not self._need_cols(cats):
            return
        v = self._dlg(tr("act_encode"), [
            {"key": "column", "label": tr("f_column"), "kind": "combo", "items": [(c, c) for c in cats]},
            {"key": "method", "label": tr("f_method"), "kind": "combo", "items": [(tr("enc_onehot"), "onehot"), (tr("enc_label"), "label")]}],
            tr("encode_help"))
        if v:
            self.win.apply_op({"op": "encode", "column": v["column"], "method": v["method"]})

    def filter_rows(self):
        if not self.win.has_data():
            return
        d = FilterDialog(self.win, self._cols())
        if d.exec_() == QDialog.Accepted:
            conds = d.conditions()
            v = d.values()
            self.win.apply_op({"op": "filter", "conditions": conds, "logic": v["logic"], "mode": v["mode"]})

    def sort(self):
        if not self.win.has_data():
            return
        v = self._dlg(tr("act_sort"), [
            {"key": "column", "label": tr("f_column"), "kind": "combo", "items": [(c, c) for c in self._cols()]},
            {"key": "ascending", "label": tr("f_ascending"), "kind": "check", "default": True}])
        if v:
            self.win.apply_op({"op": "sort", "column": v["column"], "ascending": v["ascending"]})

    def text_cleanup(self):
        if not self.win.has_data():
            return
        texts = self._cols(is_texty)
        if not self._need_cols(texts):
            return
        v = self._dlg(tr("act_text"), [
            {"key": "columns", "label": tr("f_columns_optional"), "kind": "multi", "items": [(c, c) for c in texts]},
            {"key": "case", "label": tr("f_case"), "kind": "combo",
             "items": [(tr("case_none"), "none"), (tr("case_lower"), "lower"), (tr("case_upper"), "upper"), (tr("case_title"), "title")]}],
            tr("text_help"))
        if v:
            self.win.apply_op({"op": "strip_text", "columns": v["columns"], "case": v["case"]})

    def computed(self):
        if not self.win.has_data():
            return
        v = self._dlg(tr("act_computed"), [
            {"key": "name", "label": tr("f_new_name"), "kind": "text", "placeholder": tr("ph_new_col")},
            {"key": "expr", "label": tr("f_expression"), "kind": "text", "placeholder": "score / study_hours"}],
            tr("computed_help", columns=", ".join(self._cols(is_num)[:6])))
        if v:
            self.win.apply_op({"op": "add_column", "name": v["name"], "expr": v["expr"]})

    def reset_all(self):
        dh = self.win.dh
        if not dh or not dh.log:
            return
        if self.win.confirm(tr("act_reset"), tr("confirm_reset"), danger=True):
            dh.reset_all()
            self.win.on_data_changed()
            self.win.toast(tr("reset_done"), "info")
