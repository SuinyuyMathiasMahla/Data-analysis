"""Safe arithmetic formula evaluator for derived columns (no eval/exec).

Syntax: column names as bare identifiers or [Column Name]; + - * / ** ^ % ; parentheses;
functions sqrt, log, log10, exp, abs, round, min2, max2.
"""
import ast
import re

import numpy as np
import pandas as pd


class FormulaError(ValueError):
    pass


_FUNCS = {
    "sqrt": np.sqrt, "log": np.log, "ln": np.log, "log10": np.log10, "exp": np.exp,
    "abs": np.abs, "round": np.round, "min2": np.minimum, "max2": np.maximum,
}
_BIN = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide,
        ast.Pow: np.power, ast.Mod: np.mod}
MAX_LEN = 300


def _prepare(formula: str, columns: list[str]):
    if len(formula) > MAX_LEN:
        raise FormulaError("Formula is too long.")
    mapping = {}

    def repl(m):
        name = m.group(1).strip()
        if name not in columns:
            raise FormulaError(f"Unknown column: [{name}]")
        key = f"__c{len(mapping)}"
        mapping[key] = name
        return key

    expr = re.sub(r"\[([^\]]+)\]", repl, formula)
    # bare identifiers that exactly match a column name (longest first)
    for col in sorted(columns, key=len, reverse=True):
        if re.fullmatch(r"[A-Za-z_]\w*", col) and col not in _FUNCS:
            def sub_bare(m, col=col):
                key = f"__c{len(mapping)}"
                mapping[key] = col
                return key
            expr = re.sub(rf"(?<![\w.]){re.escape(col)}(?![\w(])", sub_bare, expr)
    expr = expr.replace("^", "**")
    return expr, mapping


def evaluate(formula: str, df: pd.DataFrame, numeric_cols: list[str]) -> pd.Series:
    formula = (formula or "").strip()
    if not formula:
        raise FormulaError("Enter a formula.")
    expr, mapping = _prepare(formula, list(df.columns))
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise FormulaError("The formula is not valid arithmetic.") from exc

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                return float(node.value)
            raise FormulaError("Only numbers are allowed as constants.")
        if isinstance(node, ast.Name):
            if node.id in mapping:
                col = mapping[node.id]
                if col not in numeric_cols:
                    raise FormulaError(f"Column '{col}' is not numeric.")
                return df[col].astype(float)
            raise FormulaError(f"Unknown name: {node.id}")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            v = ev(node.operand)
            return -v if isinstance(node.op, ast.USub) else v
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and isinstance(right, float) and abs(right) > 10:
                raise FormulaError("Exponent is too large.")
            with np.errstate(all="ignore"):
                return _BIN[type(node.op)](left, right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
            if node.keywords:
                raise FormulaError("Keyword arguments are not allowed.")
            args = [ev(a) for a in node.args]
            with np.errstate(all="ignore"):
                return _FUNCS[node.func.id](*args)
        raise FormulaError("Unsupported expression. Use numbers, columns, + - * / ^ and basic functions.")

    result = ev(tree)
    if not isinstance(result, pd.Series):
        result = pd.Series(float(result), index=df.index)
    return result.replace([np.inf, -np.inf], np.nan).astype(float)
