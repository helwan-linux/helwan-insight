"""Human readable descriptions of cleaning operations (used by history list, report and script export)."""


def _cols(cols, limit=4):
    cols = list(cols or [])
    if len(cols) > limit:
        return ", ".join(cols[:limit]) + f" +{len(cols) - limit}"
    return ", ".join(cols)


def describe_op(op, tr):
    n = op.get("op")
    if n == "fill_missing":
        return tr("op_fill_missing", columns=_cols(op.get("columns")), strategy=tr("strat_" + str(op.get("strategy"))))
    if n == "drop_missing":
        return tr("op_drop_missing", columns=_cols(op.get("columns")) or tr("all_columns"))
    if n == "drop_missing_cols":
        return tr("op_drop_missing_cols", threshold=op.get("threshold"))
    if n == "drop_duplicates":
        return tr("op_drop_duplicates")
    if n == "change_type":
        return tr("op_change_type", column=op.get("column"), to=tr("type_" + str(op.get("to"))))
    if n == "rename":
        return tr("op_rename", old=op.get("old"), new=op.get("new"))
    if n == "drop_columns":
        return tr("op_drop_columns", columns=_cols(op.get("columns")))
    if n == "outliers":
        return tr("op_outliers", column=op.get("column"), action=tr("out_" + str(op.get("action"))))
    if n == "scale":
        return tr("op_scale", columns=_cols(op.get("columns")), method=tr("scale_" + str(op.get("method"))))
    if n == "encode":
        return tr("op_encode", column=op.get("column"), method=tr("enc_" + str(op.get("method", "onehot"))))
    if n == "filter":
        return tr("op_filter", count=len(op.get("conditions", [])))
    if n == "sort":
        return tr("op_sort", column=op.get("column"))
    if n == "strip_text":
        return tr("op_strip_text", columns=_cols(op.get("columns")) or tr("all_text_columns"))
    if n == "add_column":
        return tr("op_add_column", name=op.get("name"))
    return str(n)
