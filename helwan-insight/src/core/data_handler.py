"""
Helwan Insight data engine (no Qt).

* robust loading (encoding / delimiter detection, Excel sheets, JSON) with light type inference
* every change is an *operation* (a dict) -> applied by `apply()`, recorded in history, undo/redo-able,
  and convertible to a reproducible pandas script (`to_python_script`)
* written for pandas 2.x and 3.x (no chained inplace calls)
"""
import csv
import inspect
import io
import json
import os
import re

import numpy as np
import pandas as pd


class DataError(Exception):
    """Error carrying an i18n key (translated by the UI) and format arguments."""

    def __init__(self, key, **args):
        super().__init__(key)
        self.key, self.args_ = key, args


# ----------------------------------------------------------------------------
# helpers shared by the engine AND embedded verbatim in exported scripts
# ----------------------------------------------------------------------------
def _bounds(s, rule="iqr", k=1.5):
    s = pd.to_numeric(s, errors="coerce")
    if rule == "zscore":
        mu, sd = s.mean(), s.std()
        return mu - k * sd, mu + k * sd
    q1, q3 = s.quantile(0.25), s.quantile(0.75)
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


def _to_bool(v):
    if pd.isna(v):
        return pd.NA
    t = str(v).strip().lower()
    if t in ("true", "yes", "y", "t", "1", "1.0", "نعم"):
        return True
    if t in ("false", "no", "n", "f", "0", "0.0", "لا"):
        return False
    return pd.NA


def _mask(df, col, op, val):
    s = df[col]
    if op in ("isnull", "notnull"):
        m = s.isna()
        return m if op == "isnull" else ~m
    if op in ("contains", "startswith", "endswith"):
        t = s.astype("string").str
        return getattr(t, op)(str(val), na=False) if op != "contains" else t.contains(str(val), case=False, regex=False, na=False)
    if op == "in":
        items = [x.strip() for x in str(val).split(",")]
        return s.astype("string").isin(items).fillna(False)
    if pd.api.types.is_numeric_dtype(s):
        val = float(val)
    elif pd.api.types.is_datetime64_any_dtype(s):
        val = pd.to_datetime(val)
    else:
        val = str(val)
        s = s.astype("string")
    ops = {"==": s == val, "!=": s != val, ">": s > val, ">=": s >= val, "<": s < val, "<=": s <= val}
    return ops[op].fillna(False)


def is_texty(s):
    return pd.api.types.is_string_dtype(s) or pd.api.types.is_object_dtype(s)


def is_num(s):
    return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)


_NUMERIC_STRATEGIES = {"mean", "median", "interpolate"}
_ENCODINGS = ("utf-8-sig", "utf-8", "cp1256", "cp1252", "latin-1")
_DATE_RE = re.compile(r"^\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})([ T]\d{1,2}:\d{2}(:\d{2})?)?\s*$")


class DataHandler:
    MAX_HISTORY = 25

    def __init__(self, file_path=None):
        self.file_path = file_path
        self.df = None
        self.load_info = {}
        self.original = None
        self._undo, self._redo = [], []
        self.log = []  # applied operations (for history list / script export)

    @classmethod
    def from_frame(cls, df, name="sample"):
        h = cls()
        h.df = df.reset_index(drop=True)
        h.original = h.df.copy()
        h.load_info = {"file": name, "encoding": "", "delimiter": "", "sheet": "", "converted": [],
                       "rows": int(h.df.shape[0]), "cols": int(h.df.shape[1])}
        return h

    # ------------------------------------------------------------------ loading
    @staticmethod
    def list_sheets(path):
        if path.lower().endswith((".xlsx", ".xlsm", ".xls")):
            try:
                return pd.ExcelFile(path).sheet_names
            except ImportError:
                raise DataError("err_excel_engine")
            except Exception as e:
                raise DataError("err_read", error=str(e))
        return []

    def load_data(self, sheet=None, infer=True):
        path = self.file_path
        if not path:
            raise DataError("err_no_path")
        if not os.path.exists(path):
            raise DataError("err_not_found", path=path)
        ext = os.path.splitext(path)[1].lower()
        info = {"file": os.path.basename(path), "encoding": "", "delimiter": "", "sheet": sheet or "", "converted": []}
        try:
            if ext in (".csv", ".tsv", ".txt"):
                df = self._read_text(path, info)
            elif ext in (".xlsx", ".xlsm", ".xls"):
                df = pd.read_excel(path, sheet_name=sheet or 0)
            elif ext == ".json":
                df = self._read_json(path)
            else:
                raise DataError("err_unsupported", ext=ext or "?")
        except DataError:
            raise
        except ImportError:
            raise DataError("err_excel_engine")
        except pd.errors.EmptyDataError:
            raise DataError("err_empty")
        except Exception as e:
            raise DataError("err_read", error=str(e))
        if df is None or df.shape[0] == 0 or df.shape[1] == 0:
            raise DataError("err_empty")
        df.columns = self._clean_headers(df.columns)
        if infer:
            df = self._infer_types(df, info)
        self.df = df.reset_index(drop=True)
        self.original = self.df.copy()
        self._undo, self._redo, self.log = [], [], []
        info.update(rows=int(self.df.shape[0]), cols=int(self.df.shape[1]))
        self.load_info = info
        return self.df

    def _read_text(self, path, info):
        last = None
        with open(path, "rb") as f:
            raw = f.read(200_000)
        if not raw.strip():
            raise DataError("err_empty")
        for enc in _ENCODINGS:
            try:
                sample = raw.decode(enc, errors="strict")
            except UnicodeDecodeError:
                continue
            delim = ","
            try:
                delim = csv.Sniffer().sniff(sample[:20000], delimiters=",;\t|").delimiter
            except csv.Error:
                if path.lower().endswith(".tsv"):
                    delim = "\t"
            try:
                df = pd.read_csv(path, encoding=enc, sep=delim, engine="python" if len(delim) > 1 else "c",
                                 on_bad_lines="skip", skipinitialspace=True)
                info["encoding"], info["delimiter"] = enc, delim
                return df
            except pd.errors.EmptyDataError:
                raise DataError("err_empty")
            except Exception as e:  # try next encoding
                last = e
        raise DataError("err_read", error=str(last))

    @staticmethod
    def _read_json(path):
        try:
            return pd.read_json(path)
        except ValueError:
            return pd.read_json(path, lines=True)

    @staticmethod
    def _clean_headers(cols):
        out, seen = [], {}
        for i, c in enumerate(cols):
            name = str(c).strip() or f"column_{i + 1}"
            if name in seen:
                seen[name] += 1
                name = f"{name}_{seen[name]}"
            else:
                seen[name] = 0
            out.append(name)
        return out

    def _infer_types(self, df, info):
        for col in df.columns:
            s = df[col]
            if not is_texty(s):
                continue
            nn = s.dropna().astype(str).str.strip()
            nn = nn[nn != ""]
            if nn.empty:
                continue
            cleaned = nn.str.replace(",", "", regex=False).str.replace("%", "", regex=False)
            num = pd.to_numeric(cleaned, errors="coerce")
            if num.notna().mean() >= 0.95:
                full = pd.to_numeric(s.astype("string").str.strip().str.replace(",", "", regex=False)
                                     .str.replace("%", "", regex=False), errors="coerce")
                df[col] = full
                info["converted"].append((col, "numeric"))
                continue
            if nn.str.match(_DATE_RE).mean() >= 0.95:
                parsed = pd.to_datetime(s, errors="coerce")
                if parsed.notna().sum() >= 0.9 * len(nn):
                    df[col] = parsed
                    info["converted"].append((col, "datetime"))
        return df

    # ------------------------------------------------------------------ accessors
    def _need(self):
        if self.df is None:
            raise DataError("err_no_data")
        return self.df

    def get_dataframe(self):
        return self._need()

    def get_column_names(self):
        return self._need().columns.tolist()

    def get_numerical_columns(self):
        d = self._need()
        return [c for c in d.columns if is_num(d[c])]

    def get_categorical_columns(self):
        d = self._need()
        return [c for c in d.columns if not is_num(d[c]) and not pd.api.types.is_datetime64_any_dtype(d[c])]

    def get_datetime_columns(self):
        d = self._need()
        return [c for c in d.columns if pd.api.types.is_datetime64_any_dtype(d[c])]

    def get_text_columns(self):
        d = self._need()
        return [c for c in d.columns if is_texty(d[c])]

    # ------------------------------------------------------------------ history
    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    def undo(self):
        if not self._undo:
            return None
        df, log = self._undo.pop()
        self._redo.append((self.df, list(self.log)))
        self.df, self.log = df, log
        return self.df

    def redo(self):
        if not self._redo:
            return None
        df, log = self._redo.pop()
        self._undo.append((self.df, list(self.log)))
        self.df, self.log = df, log
        return self.df

    def reset_all(self):
        self._need()
        self._undo.append((self.df, list(self.log)))
        self.df, self.log, self._redo = self.original.copy(), [], []

    # ------------------------------------------------------------------ operations
    def apply(self, op):
        """Apply one operation dict. Returns a result dict; raises DataError."""
        df = self._need()
        name = op.get("op")
        fn = getattr(self, "_op_" + str(name), None)
        if not fn:
            raise DataError("err_unknown_op", op=str(name))
        before = df
        work = df.copy()
        new_df, result = fn(work, op)
        result = dict(result or {})
        result["rows_before"], result["cols_before"] = before.shape
        result["rows_after"], result["cols_after"] = new_df.shape
        self._undo.append((before, list(self.log)))
        self._undo = self._undo[-self.MAX_HISTORY:]
        self._redo = []
        self.df = new_df.reset_index(drop=True) if name in ("drop_missing", "drop_duplicates", "outliers", "filter", "sort") else new_df
        self.log.append(dict(op))
        return result

    def apply_batch(self, ops):
        """Apply several operations as ONE undo step. Returns the list of results."""
        self._need()
        snapshot = (self.df, list(self.log))
        depth = len(self._undo)
        results = []
        try:
            for op in ops:
                results.append(self.apply(op))
        except DataError:
            self.df, self.log = snapshot
            self._undo = self._undo[:depth]
            raise
        self._undo = self._undo[:depth] + [snapshot]
        self._undo = self._undo[-self.MAX_HISTORY:]
        return results

    def _cols(self, df, cols):
        cols = list(cols or [])
        for c in cols:
            if c not in df.columns:
                raise DataError("err_col_missing", column=c)
        return cols

    def _op_fill_missing(self, df, op):
        cols = self._cols(df, op.get("columns"))
        strat, value = op.get("strategy"), op.get("value")
        if not cols:
            raise DataError("err_no_columns")
        if strat not in ("mean", "median", "mode", "zero", "ffill", "bfill", "interpolate", "value"):
            raise DataError("err_unknown_op", op=str(strat))
        if strat == "value" and (value is None or str(value) == ""):
            raise DataError("err_no_fill_value")
        filled, skipped = 0, []
        for c in cols:
            s = df[c]
            n = int(s.isna().sum())
            if n == 0:
                continue
            if strat in _NUMERIC_STRATEGIES and not is_num(s):
                skipped.append(c)
                continue
            if strat == "mean":
                df[c] = s.fillna(s.mean())
            elif strat == "median":
                df[c] = s.fillna(s.median())
            elif strat == "mode":
                m = s.mode(dropna=True)
                if m.empty:
                    skipped.append(c)
                    continue
                df[c] = s.fillna(m.iloc[0])
            elif strat == "zero":
                df[c] = s.fillna(0) if is_num(s) else s.fillna("0")
            elif strat == "ffill":
                df[c] = s.ffill()
            elif strat == "bfill":
                df[c] = s.bfill()
            elif strat == "interpolate":
                df[c] = s.interpolate(limit_direction="both")
            elif strat == "value":
                if value is None or str(value) == "":
                    raise DataError("err_no_fill_value")
                v = value
                if is_num(s):
                    try:
                        v = float(value)
                        v = int(v) if float(v).is_integer() and pd.api.types.is_integer_dtype(s) else v
                    except ValueError:
                        raise DataError("err_fill_not_number", column=c)
                elif pd.api.types.is_datetime64_any_dtype(s):
                    try:
                        v = pd.to_datetime(value)
                    except Exception:
                        raise DataError("err_fill_not_date", column=c)
                df[c] = s.fillna(v)
            else:
                raise DataError("err_unknown_op", op=str(strat))
            filled += n - int(df[c].isna().sum())
        return df, {"affected": filled, "skipped": skipped}

    def _op_drop_missing(self, df, op):
        cols = self._cols(df, op.get("columns")) or None
        n = len(df)
        df = df.dropna(subset=cols, how=op.get("how", "any"))
        return df, {"affected": n - len(df)}

    def _op_drop_missing_cols(self, df, op):
        thr = float(op.get("threshold", 50))
        pct = df.isna().mean() * 100
        drop = pct[pct >= thr].index.tolist()
        return df.drop(columns=drop), {"affected": len(drop), "columns": drop}

    def _op_drop_duplicates(self, df, op):
        subset = self._cols(df, op.get("subset")) or None
        n = len(df)
        df = df.drop_duplicates(subset=subset, keep=op.get("keep", "first"))
        return df, {"affected": n - len(df)}

    def _op_change_type(self, df, op):
        c, to = self._cols(df, [op.get("column")])[0], op.get("to")
        s, before_na = df[c], int(df[c].isna().sum())
        if to == "int":
            new = pd.to_numeric(s, errors="coerce").round().astype("Int64")
        elif to == "float":
            new = pd.to_numeric(s, errors="coerce").astype("float64")
        elif to == "str":
            new = s.astype("string")
        elif to == "datetime":
            new = pd.to_datetime(s, errors="coerce")
        elif to == "category":
            new = s.astype("category")
        elif to == "bool":
            new = s.map(_to_bool).astype("boolean")
        else:
            raise DataError("err_unknown_type", type=str(to))
        lost = int(new.isna().sum()) - before_na
        if lost > 0 and not op.get("coerce", True):
            raise DataError("err_convert_loss", column=c, count=lost)
        df[c] = new
        return df, {"affected": int(len(df)), "coerced": max(lost, 0)}

    def _op_rename(self, df, op):
        old, new = op.get("old"), (op.get("new") or "").strip()
        self._cols(df, [old])
        if not new:
            raise DataError("err_empty_name")
        if new in df.columns and new != old:
            raise DataError("err_name_exists", name=new)
        return df.rename(columns={old: new}), {"affected": 1}

    def _op_drop_columns(self, df, op):
        cols = self._cols(df, op.get("columns"))
        if not cols:
            raise DataError("err_no_columns")
        if len(cols) >= df.shape[1]:
            raise DataError("err_drop_all")
        return df.drop(columns=cols), {"affected": len(cols)}

    def _op_outliers(self, df, op):
        c = self._cols(df, [op.get("column")])[0]
        if not is_num(df[c]):
            raise DataError("err_not_numeric", column=c)
        rule, k = op.get("rule", "iqr"), float(op.get("k", 1.5 if op.get("rule", "iqr") == "iqr" else 3))
        lo, hi = _bounds(df[c], rule, k)
        m = (df[c] < lo) | (df[c] > hi)
        n, action = int(m.sum()), op.get("action", "remove")
        if action == "remove":
            df = df[~m]
        elif action == "median":
            df.loc[m, c] = df[c].median()
        elif action == "mean":
            df.loc[m, c] = df[c].mean()
        elif action == "clip":
            df[c] = df[c].clip(lo, hi)
        else:
            raise DataError("err_unknown_op", op=str(action))
        return df, {"affected": n, "low": float(lo), "high": float(hi)}

    def _op_scale(self, df, op):
        cols = self._cols(df, op.get("columns"))
        if not cols:
            raise DataError("err_no_columns")
        method, inplace = op.get("method", "zscore"), bool(op.get("inplace"))
        for c in cols:
            if not is_num(df[c]):
                raise DataError("err_not_numeric", column=c)
            s = df[c].astype(float)
            if method == "minmax":
                rng = s.max() - s.min()
                new = (s - s.min()) / rng if rng else s * 0
            elif method == "zscore":
                sd = s.std()
                new = (s - s.mean()) / sd if sd else s * 0
            elif method == "robust":
                iqr = s.quantile(0.75) - s.quantile(0.25)
                new = (s - s.median()) / iqr if iqr else s * 0
            else:
                raise DataError("err_unknown_op", op=str(method))
            target = c if inplace else f"{c}_{method}"
            df[target] = new
        return df, {"affected": len(cols)}

    def _op_encode(self, df, op):
        c = self._cols(df, [op.get("column")])[0]
        if op.get("method", "onehot") == "label":
            df[c] = df[c].astype("category").cat.codes
        else:
            if df[c].nunique(dropna=True) > 60:
                raise DataError("err_too_many_categories", column=c)
            df = pd.get_dummies(df, columns=[c], dtype=int)
        return df, {"affected": 1}

    def _op_filter(self, df, op):
        conds = op.get("conditions") or []
        if not conds:
            raise DataError("err_no_conditions")
        masks = []
        for col, o, val in conds:
            self._cols(df, [col])
            try:
                masks.append(_mask(df, col, o, val))
            except (ValueError, TypeError):
                raise DataError("err_bad_condition", column=col)
        m = masks[0]
        for x in masks[1:]:
            m = (m & x) if op.get("logic", "and") == "and" else (m | x)
        n = len(df)
        df = df[m] if op.get("mode", "keep") == "keep" else df[~m]
        return df, {"affected": n - len(df)}

    def _op_sort(self, df, op):
        c = self._cols(df, [op.get("column")])[0]
        return df.sort_values(c, ascending=bool(op.get("ascending", True)), kind="stable"), {"affected": len(df)}

    def _op_strip_text(self, df, op):
        cols = self._cols(df, op.get("columns")) or self.get_text_columns()
        case, changed = op.get("case", "none"), 0
        for c in cols:
            if not is_texty(df[c]):
                continue
            old = df[c].astype("string")
            new = old.str.strip().str.replace(r"\s+", " ", regex=True)
            if case in ("lower", "upper", "title"):
                new = getattr(new.str, case)()
            changed += int((old.fillna("") != new.fillna("")).sum())
            df[c] = new
        return df, {"affected": changed}

    def _op_add_column(self, df, op):
        name, expr = (op.get("name") or "").strip(), (op.get("expr") or "").strip()
        if not name:
            raise DataError("err_empty_name")
        if name in df.columns:
            raise DataError("err_name_exists", name=name)
        if not expr or "__" in expr or "import" in expr:
            raise DataError("err_bad_expression")
        try:
            df[name] = df.eval(expr, engine="python")
        except Exception as e:
            raise DataError("err_expression", error=str(e))
        return df, {"affected": len(df)}

    # ------------------------------------------------------------------ convenience wrappers (kept for API compatibility)
    def drop_duplicates(self):
        return self.apply({"op": "drop_duplicates"})["affected"]

    def rename_column(self, old, new):
        self.apply({"op": "rename", "old": old, "new": new})

    def change_column_type(self, column, new_type):
        self.apply({"op": "change_type", "column": column, "to": new_type})

    # ------------------------------------------------------------------ saving
    def save_data(self, path):
        d = self._need()
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in (".csv", ""):
                d.to_csv(path if ext else path + ".csv", index=False, encoding="utf-8-sig")
            elif ext in (".xlsx", ".xlsm"):
                d.to_excel(path, index=False)
            elif ext == ".json":
                d.to_json(path, orient="records", force_ascii=False, indent=2, date_format="iso")
            elif ext == ".tsv":
                d.to_csv(path, index=False, sep="\t", encoding="utf-8-sig")
            else:
                raise DataError("err_unsupported", ext=ext)
        except DataError:
            raise
        except Exception as e:
            raise DataError("err_save", error=str(e))

    # ------------------------------------------------------------------ reproducible script
    def to_python_script(self, source_path=None):
        helpers = "\n".join(inspect.getsource(f).rstrip() + "\n" for f in (_bounds, _to_bool, _mask))
        lines = ["#!/usr/bin/env python3", '"""Cleaning steps exported by Helwan Insight."""',
                 "import pandas as pd", "", helpers,
                 f"df = pd.read_csv({(source_path or 'your_file.csv')!r})  # adjust the loader to your file type", ""]
        for op in self.log:
            lines.append(op_to_code(op))
        lines += ["", "df.to_csv('cleaned.csv', index=False, encoding='utf-8-sig')", ""]
        return "\n".join(lines)


def op_to_code(op):
    n = op.get("op")
    cols = op.get("columns")
    if n == "fill_missing":
        out = []
        for c in cols:
            s = f"df[{c!r}]"
            st = op["strategy"]
            expr = {"mean": f"{s}.fillna({s}.mean())", "median": f"{s}.fillna({s}.median())",
                    "mode": f"{s}.fillna({s}.mode().iloc[0])", "zero": f"{s}.fillna(0)",
                    "ffill": f"{s}.ffill()", "bfill": f"{s}.bfill()",
                    "interpolate": f"{s}.interpolate(limit_direction='both')",
                    "value": f"{s}.fillna({op.get('value')!r})"}[st]
            out.append(f"df[{c!r}] = {expr}")
        return "\n".join(out)
    if n == "drop_missing":
        sub = f"subset={cols!r}, " if cols else ""
        return f"df = df.dropna({sub}how={op.get('how', 'any')!r}).reset_index(drop=True)"
    if n == "drop_missing_cols":
        return f"df = df.loc[:, (df.isna().mean() * 100) < {float(op.get('threshold', 50))!r}]"
    if n == "drop_duplicates":
        sub = f"subset={op.get('subset')!r}, " if op.get("subset") else ""
        return f"df = df.drop_duplicates({sub}keep={op.get('keep', 'first')!r}).reset_index(drop=True)"
    if n == "change_type":
        c, to = op["column"], op["to"]
        conv = {"int": f"pd.to_numeric(df[{c!r}], errors='coerce').round().astype('Int64')",
                "float": f"pd.to_numeric(df[{c!r}], errors='coerce').astype('float64')", "str": f"df[{c!r}].astype('string')",
                "datetime": f"pd.to_datetime(df[{c!r}], errors='coerce')", "category": f"df[{c!r}].astype('category')",
                "bool": f"df[{c!r}].map(_to_bool).astype('boolean')"}[to]
        return f"df[{c!r}] = {conv}"
    if n == "rename":
        return f"df = df.rename(columns={{{op['old']!r}: {op['new'].strip()!r}}})"
    if n == "drop_columns":
        return f"df = df.drop(columns={cols!r})"
    if n == "outliers":
        c, rule = op["column"], op.get("rule", "iqr")
        k = float(op.get("k", 1.5 if rule == "iqr" else 3))
        head = f"lo, hi = _bounds(df[{c!r}], {rule!r}, {k!r})\nmask = (df[{c!r}] < lo) | (df[{c!r}] > hi)\n"
        a = op.get("action", "remove")
        tail = {"remove": "df = df[~mask].reset_index(drop=True)",
                "median": f"df.loc[mask, {c!r}] = df[{c!r}].median()",
                "mean": f"df.loc[mask, {c!r}] = df[{c!r}].mean()",
                "clip": f"df[{c!r}] = df[{c!r}].clip(lo, hi)"}[a]
        return head + tail
    if n == "scale":
        out = []
        for c in cols:
            s, m = f"df[{c!r}].astype(float)", op.get("method", "zscore")
            expr = {"minmax": f"({s} - {s}.min()) / ({s}.max() - {s}.min())", "zscore": f"({s} - {s}.mean()) / {s}.std()",
                    "robust": f"({s} - {s}.median()) / ({s}.quantile(0.75) - {s}.quantile(0.25))"}[m]
            target = c if op.get("inplace") else f"{c}_{m}"
            out.append(f"df[{target!r}] = {expr}")
        return "\n".join(out)
    if n == "encode":
        c = op["column"]
        if op.get("method", "onehot") == "label":
            return f"df[{c!r}] = df[{c!r}].astype('category').cat.codes"
        return f"df = pd.get_dummies(df, columns=[{c!r}], dtype=int)"
    if n == "filter":
        masks = [f"_mask(df, {c!r}, {o!r}, {v!r})" for c, o, v in op["conditions"]]
        comb = (" & " if op.get("logic", "and") == "and" else " | ").join(masks)
        sel = "mask" if op.get("mode", "keep") == "keep" else "~mask"
        return f"mask = {comb}\ndf = df[{sel}].reset_index(drop=True)"
    if n == "sort":
        return f"df = df.sort_values({op['column']!r}, ascending={bool(op.get('ascending', True))!r}, kind='stable').reset_index(drop=True)"
    if n == "strip_text":
        out = []
        case = op.get("case", "none")
        target = repr(cols) if cols else "[c for c in df.columns if pd.api.types.is_string_dtype(df[c]) or pd.api.types.is_object_dtype(df[c])]"
        out.append(f"for c in {target}:")
        out.append("    t = df[c].astype('string').str.strip().str.replace(r'\\s+', ' ', regex=True)")
        if case in ("lower", "upper", "title"):
            out.append(f"    t = t.str.{case}()")
        out.append("    df[c] = t")
        return "\n".join(out)
    if n == "add_column":
        return f"df[{op['name'].strip()!r}] = df.eval({op['expr'].strip()!r}, engine='python')"
    return f"# unsupported operation: {n}"
