"""Statistics, profiling and data-quality analysis (no Qt). Everything user-facing is returned as
i18n *keys* + arguments so the UI can show it in either language."""
import math

import numpy as np
import pandas as pd
from scipy import stats as sps

from core.data_handler import DataError, _bounds, is_num, is_texty


# ----------------------------------------------------------------------------
# column kinds / profile
# ----------------------------------------------------------------------------
def column_kind(s):
    if pd.api.types.is_bool_dtype(s):
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "datetime"
    if is_num(s):
        nun = s.nunique(dropna=True)
        if pd.api.types.is_integer_dtype(s) and nun <= 8 and len(s) >= 30:
            return "categorical"  # small-integer codes behave like categories
        return "numeric"
    n = len(s.dropna())
    nun = s.nunique(dropna=True)
    if n and nun / n > 0.8 and nun > 30:
        return "text"
    return "categorical"


def outlier_count(s, rule="iqr", k=1.5):
    s = pd.to_numeric(s, errors="coerce").dropna()
    if len(s) < 4:
        return 0
    lo, hi = _bounds(s, rule, k)
    return int(((s < lo) | (s > hi)).sum())


def profile(df):
    rows = []
    n = len(df)
    for c in df.columns:
        s = df[c]
        kind = column_kind(s)
        miss = int(s.isna().sum())
        p = {"name": c, "dtype": str(s.dtype), "kind": kind, "missing": miss,
             "missing_pct": round(100 * miss / n, 2) if n else 0.0, "unique": int(s.nunique(dropna=True))}
        if is_num(s):
            v = s.dropna().astype(float)
            if len(v):
                p.update(min=float(v.min()), max=float(v.max()), mean=float(v.mean()), median=float(v.median()),
                         std=float(v.std()) if len(v) > 1 else 0.0, q1=float(v.quantile(.25)), q3=float(v.quantile(.75)),
                         skew=float(v.skew()) if len(v) > 2 else 0.0, zeros=int((v == 0).sum()),
                         outliers=outlier_count(v))
        elif pd.api.types.is_datetime64_any_dtype(s):
            v = s.dropna()
            if len(v):
                p.update(min=v.min(), max=v.max())
        else:
            vc = s.value_counts(dropna=True)
            p["top"] = [(str(k), int(x)) for k, x in vc.head(5).items()]
        rows.append(p)
    return rows


# ----------------------------------------------------------------------------
# data quality
# ----------------------------------------------------------------------------
def quality(df):
    """Return (score 0-100, issues). Issue: dict(level, key, args, fix(op dict|None))."""
    issues, score = [], 100.0
    n, m = df.shape
    if n == 0 or m == 0:
        return 0, issues

    def add(level, key, fix=None, penalty=0.0, **args):
        nonlocal score
        issues.append({"level": level, "key": key, "args": args, "fix": fix})
        score -= penalty

    dups = int(df.duplicated().sum())
    if dups:
        add("warn", "q_duplicates", {"op": "drop_duplicates"}, min(15, 100 * dups / n * 1.5), count=dups, pct=round(100 * dups / n, 1))

    miss_total = int(df.isna().sum().sum())
    if miss_total:
        pct = 100 * miss_total / (n * m)
        add("warn" if pct < 20 else "bad", "q_missing", None, min(30, pct * 1.5), count=miss_total, pct=round(pct, 1))
        for c in df.columns:
            k = int(df[c].isna().sum())
            if not k:
                continue
            cp = 100 * k / n
            if cp >= 60:
                add("bad", "q_col_mostly_missing", {"op": "drop_columns", "columns": [c]}, 4, column=c, pct=round(cp, 1))
            else:
                strat = "median" if is_num(df[c]) and column_kind(df[c]) == "numeric" else "mode"
                add("info", "q_col_missing", {"op": "fill_missing", "columns": [c], "strategy": strat}, 0,
                    column=c, count=k, pct=round(cp, 1), strategy=strat)

    for c in df.columns:
        s = df[c]
        if s.nunique(dropna=True) <= 1 and n > 1:
            add("warn", "q_constant", {"op": "drop_columns", "columns": [c]}, 3, column=c)
        if is_texty(s):
            t = s.dropna().astype(str)
            if len(t) and int((t != t.str.strip().str.replace(r"\s+", " ", regex=True)).sum()):
                add("info", "q_whitespace", {"op": "strip_text", "columns": [c]}, 2, column=c,
                    count=int((t != t.str.strip().str.replace(r"\s+", " ", regex=True)).sum()))
        if is_num(s) and column_kind(s) == "numeric":
            oc = outlier_count(s)
            if oc and oc / n <= 0.2:
                add("info", "q_outliers", {"op": "outliers", "column": c, "action": "clip", "rule": "iqr", "k": 1.5},
                    min(4, oc / n * 40), column=c, count=oc)
            if len(s.dropna()) > 8 and abs(float(s.dropna().skew())) > 2:
                add("info", "q_skewed", None, 0, column=c, skew=round(float(s.dropna().skew()), 2))
    if m and df.columns.duplicated().any():
        add("bad", "q_dup_columns", None, 5)
    if not issues:
        add("ok", "q_all_good")
    return int(max(0, min(100, round(score)))), issues


def auto_clean_plan(df):
    """Safe, conservative cleaning steps."""
    plan = []
    texts = [c for c in df.columns if is_texty(df[c])]
    if texts:
        ws = [c for c in texts if int((df[c].dropna().astype(str) != df[c].dropna().astype(str).str.strip()
                                      .str.replace(r"\s+", " ", regex=True)).sum())]
        if ws:
            plan.append({"op": "strip_text", "columns": ws})
    if df.duplicated().any():
        plan.append({"op": "drop_duplicates"})
    mostly = [c for c in df.columns if df[c].isna().mean() >= 0.6]
    if mostly and len(mostly) < df.shape[1]:
        plan.append({"op": "drop_columns", "columns": mostly})
    for c in df.columns:
        if c in mostly or not df[c].isna().any():
            continue
        if is_num(df[c]) and column_kind(df[c]) == "numeric":
            plan.append({"op": "fill_missing", "columns": [c], "strategy": "median"})
        elif not pd.api.types.is_datetime64_any_dtype(df[c]):
            plan.append({"op": "fill_missing", "columns": [c], "strategy": "mode"})
    return plan


# ----------------------------------------------------------------------------
# descriptive statistics
# ----------------------------------------------------------------------------
STAT_ROWS = ["count", "missing", "mean", "sem", "std", "cv", "min", "q1", "median", "q3", "max", "range", "iqr",
             "skew", "kurtosis", "mode"]


def descriptive(df, cols):
    out = {}
    for c in cols:
        if c not in df.columns:
            raise DataError("err_col_missing", column=c)
        s = df[c]
        if is_num(s):
            v = s.dropna().astype(float)
            col = {"count": len(v), "missing": int(s.isna().sum())}
            if len(v):
                m = v.mean()
                sd = v.std() if len(v) > 1 else float("nan")
                col.update(mean=m, sem=(sd / math.sqrt(len(v))) if len(v) > 1 else float("nan"), std=sd,
                           cv=(sd / m * 100) if m else float("nan"), min=v.min(), q1=v.quantile(.25), median=v.median(),
                           q3=v.quantile(.75), max=v.max(), range=v.max() - v.min(), iqr=v.quantile(.75) - v.quantile(.25),
                           skew=v.skew() if len(v) > 2 else float("nan"),
                           kurtosis=v.kurt() if len(v) > 3 else float("nan"))
                md = v.mode()
                col["mode"] = md.iloc[0] if len(md) else float("nan")
        else:
            v = s.dropna()
            col = {"count": len(v), "missing": int(s.isna().sum())}
            if len(v):
                md = v.mode()
                col["mode"] = md.iloc[0] if len(md) else ""
                if pd.api.types.is_datetime64_any_dtype(s):
                    col["min"], col["max"] = v.min(), v.max()
        out[c] = col
    res = pd.DataFrame(out).reindex(STAT_ROWS)
    return res.dropna(how="all")


def value_counts_table(df, col, top=15):
    vc = df[col].value_counts(dropna=False)
    total = int(vc.sum())
    t = pd.DataFrame({"value": vc.index.astype(str), "count": vc.values, "percent": (vc.values / total * 100).round(2)})
    return t.head(top)


def groupby_summary(df, by, value, funcs):
    for c in (by, value):
        if c not in df.columns:
            raise DataError("err_col_missing", column=c)
    if not is_num(df[value]):
        raise DataError("err_not_numeric", column=value)
    funcs = [f for f in funcs if f in ("count", "mean", "median", "std", "min", "max", "sum")] or ["mean"]
    g = df.groupby(by, dropna=False, observed=True)[value].agg(funcs)
    return g.reset_index()


# ----------------------------------------------------------------------------
# correlation
# ----------------------------------------------------------------------------
def correlation(df, cols=None, method="pearson"):
    nums = [c for c in (cols or df.columns) if c in df.columns and is_num(df[c])]
    if len(nums) < 2:
        raise DataError("err_need_two_numeric")
    return df[nums].astype(float).corr(method=method)


def strong_pairs(corr, thr=0.5, top=12):
    pairs = []
    cols = list(corr.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            v = corr.iloc[i, j]
            if pd.notna(v) and abs(v) >= thr:
                pairs.append((cols[i], cols[j], float(v)))
    pairs.sort(key=lambda t: -abs(t[2]))
    return pairs[:top]


# ----------------------------------------------------------------------------
# hypothesis tests
# ----------------------------------------------------------------------------
def _magnitude(v, cuts):
    v = abs(v)
    if v < cuts[0]:
        return "mag_negligible"
    if v < cuts[1]:
        return "mag_small"
    if v < cuts[2]:
        return "mag_medium"
    return "mag_large"


def _need_numeric(df, *cols):
    for c in cols:
        if c not in df.columns:
            raise DataError("err_col_missing", column=c)
        if not is_num(df[c]):
            raise DataError("err_not_numeric", column=c)


def _groups(df, value, group, wanted=None):
    _need_numeric(df, value)
    if group not in df.columns:
        raise DataError("err_col_missing", column=group)
    d = df[[value, group]].dropna()
    out = {str(k): v[value].astype(float).values for k, v in d.groupby(group, observed=True)}
    if wanted:
        out = {k: v for k, v in out.items() if k in wanted}
    return out


def _result(test, p, stats_list, interp_family, interp_args, effect=None, tables=None, warnings=None, alpha=0.05, n=None):
    sig = bool(p < alpha)
    return {"test": test, "p": float(p), "alpha": alpha, "significant": sig, "stats": stats_list,
            "effect": effect, "tables": tables or [], "warnings": warnings or [], "n": n,
            "interp": (f"interp_{interp_family}_{'sig' if sig else 'nsig'}", dict(interp_args, p=f"{p:.4f}", alpha=alpha))}


def run_test(df, kind, **p):
    alpha = float(p.get("alpha", 0.05))
    if kind in ("ttest_ind", "mannwhitney"):
        if p.get("mode", "columns") == "groups":
            g = _groups(df, p["value"], p["group"])
            if len(g) != 2:
                raise DataError("err_need_two_groups", count=len(g))
            (n1, x), (n2, y) = list(g.items())
            label = (p["value"], f"{p['group']}: {n1}", f"{p['group']}: {n2}")
        else:
            _need_numeric(df, p["a"], p["b"])
            if p["a"] == p["b"]:
                raise DataError("err_two_different")
            x, y = df[p["a"]].dropna().astype(float).values, df[p["b"]].dropna().astype(float).values
            label = (None, p["a"], p["b"])
        if len(x) < 2 or len(y) < 2:
            raise DataError("err_not_enough_data")
        warn = ["w_small_sample"] if min(len(x), len(y)) < 30 else []
        if kind == "ttest_ind":
            t, pv = sps.ttest_ind(x, y, equal_var=False)
            sp = math.sqrt(((len(x) - 1) * x.var(ddof=1) + (len(y) - 1) * y.var(ddof=1)) / (len(x) + len(y) - 2))
            d = (x.mean() - y.mean()) / sp if sp else 0.0
            st = [("stat_t", float(t)), ("stat_p", float(pv)), ("stat_mean_a", float(x.mean())), ("stat_mean_b", float(y.mean())),
                  ("stat_n_a", len(x)), ("stat_n_b", len(y))]
            eff = {"name": "eff_cohen_d", "value": float(d), "magnitude": _magnitude(d, (0.2, 0.5, 0.8))}
            return _result(kind, pv, st, "diff", {"a": label[1], "b": label[2]}, eff, warnings=warn, alpha=alpha, n=len(x) + len(y))
        u, pv = sps.mannwhitneyu(x, y, alternative="two-sided")
        rbc = 1 - 2 * u / (len(x) * len(y))
        st = [("stat_u", float(u)), ("stat_p", float(pv)), ("stat_median_a", float(np.median(x))),
              ("stat_median_b", float(np.median(y))), ("stat_n_a", len(x)), ("stat_n_b", len(y))]
        eff = {"name": "eff_rank_biserial", "value": float(rbc), "magnitude": _magnitude(rbc, (0.1, 0.3, 0.5))}
        return _result(kind, pv, st, "diff_rank", {"a": label[1], "b": label[2]}, eff, warnings=warn, alpha=alpha, n=len(x) + len(y))

    if kind == "ttest_paired":
        _need_numeric(df, p["a"], p["b"])
        if p["a"] == p["b"]:
            raise DataError("err_two_different")
        d = df[[p["a"], p["b"]]].dropna().astype(float)
        if len(d) < 2:
            raise DataError("err_not_enough_data")
        t, pv = sps.ttest_rel(d[p["a"]], d[p["b"]])
        diff = d[p["a"]] - d[p["b"]]
        dz = diff.mean() / diff.std(ddof=1) if diff.std(ddof=1) else 0.0
        st = [("stat_t", float(t)), ("stat_p", float(pv)), ("stat_mean_diff", float(diff.mean())), ("stat_n", len(d))]
        return _result(kind, pv, st, "diff", {"a": p["a"], "b": p["b"]},
                       {"name": "eff_cohen_d", "value": float(dz), "magnitude": _magnitude(dz, (0.2, 0.5, 0.8))},
                       warnings=["w_small_sample"] if len(d) < 30 else [], alpha=alpha, n=len(d))

    if kind in ("anova", "kruskal"):
        g = _groups(df, p["value"], p["group"])
        g = {k: v for k, v in g.items() if len(v) >= 2}
        if len(g) < 2:
            raise DataError("err_need_groups")
        arrays = list(g.values())
        tbl = pd.DataFrame({"group": list(g), "n": [len(a) for a in arrays], "mean": [a.mean() for a in arrays],
                            "std": [a.std(ddof=1) for a in arrays], "median": [float(np.median(a)) for a in arrays]})
        if kind == "anova":
            f, pv = sps.f_oneway(*arrays)
            allv = np.concatenate(arrays)
            ssb = sum(len(a) * (a.mean() - allv.mean()) ** 2 for a in arrays)
            sst = ((allv - allv.mean()) ** 2).sum()
            eta = ssb / sst if sst else 0.0
            st = [("stat_f", float(f)), ("stat_p", float(pv)), ("stat_groups", len(g)), ("stat_n", len(allv))]
            eff = {"name": "eff_eta2", "value": float(eta), "magnitude": _magnitude(eta, (0.01, 0.06, 0.14))}
            return _result(kind, pv, st, "groups", {"value": p["value"], "group": p["group"]}, eff,
                           [("tbl_groups", tbl)], ["w_small_sample"] if min(tbl["n"]) < 10 else [], alpha, len(allv))
        h, pv = sps.kruskal(*arrays)
        st = [("stat_h", float(h)), ("stat_p", float(pv)), ("stat_groups", len(g)), ("stat_n", int(sum(len(a) for a in arrays)))]
        return _result(kind, pv, st, "groups_rank", {"value": p["value"], "group": p["group"]}, None,
                       [("tbl_groups", tbl)], [], alpha, int(sum(len(a) for a in arrays)))

    if kind == "chi2":
        for c in (p["a"], p["b"]):
            if c not in df.columns:
                raise DataError("err_col_missing", column=c)
        if p["a"] == p["b"]:
            raise DataError("err_two_different")
        ct = pd.crosstab(df[p["a"]], df[p["b"]])
        if ct.shape[0] < 2 or ct.shape[1] < 2:
            raise DataError("err_need_two_levels")
        if ct.size > 400:
            raise DataError("err_too_many_categories", column=f"{p['a']} × {p['b']}")
        chi2, pv, dof, exp = sps.chi2_contingency(ct)
        n = ct.values.sum()
        v = math.sqrt(chi2 / (n * (min(ct.shape) - 1))) if n else 0.0
        expdf = pd.DataFrame(exp, index=ct.index, columns=ct.columns).round(2)
        warn = ["w_chi_expected"] if (exp < 5).mean() > 0.2 else []
        st = [("stat_chi2", float(chi2)), ("stat_p", float(pv)), ("stat_dof", int(dof)), ("stat_n", int(n))]
        eff = {"name": "eff_cramer_v", "value": float(v), "magnitude": _magnitude(v, (0.1, 0.3, 0.5))}
        return _result(kind, pv, st, "assoc", {"a": p["a"], "b": p["b"]}, eff,
                       [("tbl_observed", ct.reset_index()), ("tbl_expected", expdf.reset_index())], warn, alpha, int(n))

    if kind == "correlation":
        _need_numeric(df, p["a"], p["b"])
        if p["a"] == p["b"]:
            raise DataError("err_two_different")
        d = df[[p["a"], p["b"]]].dropna().astype(float)
        if len(d) < 3:
            raise DataError("err_not_enough_data")
        method = p.get("method", "pearson")
        fn = {"pearson": sps.pearsonr, "spearman": sps.spearmanr, "kendall": sps.kendalltau}[method]
        r, pv = fn(d[p["a"]], d[p["b"]])
        direction = "dir_positive" if r > 0 else "dir_negative"
        st = [("stat_r", float(r)), ("stat_p", float(pv)), ("stat_n", len(d)), ("stat_r2", float(r * r))]
        eff = {"name": "eff_r", "value": float(r), "magnitude": _magnitude(r, (0.1, 0.3, 0.5))}
        res = _result(kind, pv, st, "corr", {"a": p["a"], "b": p["b"]}, eff, alpha=alpha, n=len(d))
        res["interp"][1].update(direction=direction, magnitude=eff["magnitude"], method=method)
        return res

    if kind == "normality":
        _need_numeric(df, p["a"])
        v = df[p["a"]].dropna().astype(float).values
        if len(v) < 8:
            raise DataError("err_not_enough_data")
        if len(v) <= 5000:
            w, pv = sps.shapiro(v)
            st = [("stat_w", float(w)), ("stat_p", float(pv)), ("stat_n", len(v)), ("stat_skew", float(sps.skew(v))),
                  ("stat_kurt", float(sps.kurtosis(v)))]
        else:
            k2, pv = sps.normaltest(v)
            st = [("stat_k2", float(k2)), ("stat_p", float(pv)), ("stat_n", len(v)), ("stat_skew", float(sps.skew(v))),
                  ("stat_kurt", float(sps.kurtosis(v)))]
        res = _result(kind, pv, st, "norm", {"a": p["a"]}, None, alpha=alpha, n=len(v))
        # for normality "significant" means NOT normal; keep key names accurate
        res["interp"] = ("interp_norm_no" if pv < alpha else "interp_norm_yes", {"a": p["a"], "p": f"{pv:.4f}", "alpha": alpha})
        return res
    raise DataError("err_unknown_test", test=str(kind))


# ----------------------------------------------------------------------------
# regression
# ----------------------------------------------------------------------------
def regression(df, xs, y):
    xs = list(xs or [])
    if not xs:
        raise DataError("err_no_columns")
    _need_numeric(df, y, *xs)
    if y in xs:
        raise DataError("err_two_different")
    d = df[xs + [y]].dropna().astype(float)
    n, k = len(d), len(xs)
    if n <= k + 1:
        raise DataError("err_not_enough_data")
    X = np.column_stack([np.ones(n), d[xs].values])
    Y = d[y].values
    beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
    fitted = X @ beta
    resid = Y - fitted
    rss, tss = float((resid ** 2).sum()), float(((Y - Y.mean()) ** 2).sum())
    dof = n - k - 1
    sigma2 = rss / dof
    cov = sigma2 * np.linalg.pinv(X.T @ X)
    se = np.sqrt(np.clip(np.diag(cov), 0, None))
    with np.errstate(divide="ignore", invalid="ignore"):
        tvals = np.where(se > 0, beta / se, np.nan)
    pvals = 2 * sps.t.sf(np.abs(tvals), dof)
    r2 = 1 - rss / tss if tss else 0.0
    adj = 1 - (1 - r2) * (n - 1) / dof
    fstat = (r2 / k) / ((1 - r2) / dof) if r2 < 1 else float("inf")
    pf = float(sps.f.sf(fstat, k, dof)) if np.isfinite(fstat) else 0.0
    coef = pd.DataFrame({"term": ["(intercept)"] + xs, "coef": beta, "se": se, "t": tvals, "p": pvals})
    out = {"coef": coef, "r2": float(r2), "adj_r2": float(adj), "n": n, "f": float(fstat), "p_f": pf,
           "rmse": math.sqrt(rss / n), "y": y, "xs": xs, "dof": dof}
    if k == 1:
        out.update(x=d[xs[0]].values, yv=Y, slope=float(beta[1]), intercept=float(beta[0]))
    return out


def predict(model, values):
    b = model["coef"]["coef"].values
    return float(b[0] + sum(b[i + 1] * float(values[x]) for i, x in enumerate(model["xs"])))
