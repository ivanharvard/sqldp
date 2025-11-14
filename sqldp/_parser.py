"""Lark-based parser for .sqldp policy files.

Parses the DSL into a nested Python dict. Output matches the previous
hand-rolled parser shape:
- Top-level keys: "import" and "policy"
- Normalizes "table" -> "tables" and "column" -> "columns"
"""
from __future__ import annotations

from typing import Any, Dict, List
from lark import Lark, Transformer, v_args
from lark.exceptions import UnexpectedCharacters, UnexpectedToken
import ast
class ParseError(ValueError):
    pass



_GRAMMAR = r"""
// Entry points: only one policy source is allowed
start: import_with_policy        -> start_with_import
     | with_policy_stmt          -> start_policy_only

with_policy_stmt: "WITH" "POLICY" policy_block
import_with_policy: "IMPORT" "DB" STRING "AS" IDENT "WITH" "POLICY" policy_block

// Blocks and statements
policy_block: "{" stmt* "}"
?stmt: block_stmt | assign_stmt
assign_stmt: path "=" value
block_stmt:  path policy_block

// Paths like: global strategy epsilon | table "patients" | column "id"
path: path_token+
path_token: IDENT | STRING

// Values
?value: STRING       -> string
      | NUMBER       -> number
      | IDENT        -> ident_value
      | expr

// Simple binary arithmetic expressions (IDENT op IDENT)
expr: IDENT "+" IDENT   -> expr_add
    | IDENT "-" IDENT   -> expr_sub
    | IDENT "*" IDENT   -> expr_mul
    | IDENT "/" IDENT   -> expr_div

// Tokens
%import common.CNAME -> IDENT
%import common.SIGNED_NUMBER -> NUMBER
%import common.ESCAPED_STRING -> DQSTRING
SSTRING: /'([^'\\]|\\.)*'/
STRING: DQSTRING | SSTRING

%import common.WS
%ignore WS
COMMENT: /--[^\n]*/
%ignore COMMENT
"""


def _unquote(s: str) -> str:
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        try:
            return ast.literal_eval(s)
        except Exception:
            return s[1:-1]
    return s


def _set_nested(out: Dict, path: List[Any], value: Any):
    """Set a nested value into dict according to the DSL path.

    - Normalizes 'table'->'tables' and 'column'->'columns'.
    - If encountering tables/columns followed by a name, uses that name as key.
    - Keeps merging logic explicit and easy to follow.
    """
    def norm(k: str) -> str:
        return {"table": "tables", "column": "columns"}.get(k, k)

    cur: Dict[str, Any] = out
    i = 0
    n = len(path)
    while i < n:
        k = norm(str(path[i]))
        is_last = (i == n - 1)

        if k in ("tables", "columns") and i + 1 < n:
            name = _unquote(str(path[i + 1]))
            if k not in cur or not isinstance(cur[k], dict):
                cur[k] = {}
            if i + 1 == n - 1:
                cur[k][name] = value
                return
            if name not in cur[k] or not isinstance(cur[k][name], dict):
                cur[k][name] = {}
            cur = cur[k][name]
            i += 2
            continue

        if is_last:
            cur[k] = value
            return

        if k not in cur or not isinstance(cur[k], dict):
            cur[k] = {}
        cur = cur[k]
        i += 1


@v_args(inline=True)
class PolicyTransformer(Transformer):
    def start_with_import(self, imp):
        return {"import": imp, "policy": imp.get("policy", {})}

    def start_policy_only(self, pol):
        return {"policy": pol}

    def with_policy_stmt(self, pol):
        return pol

    def import_with_policy(self, db, alias, pol):
        return {"db": _unquote(str(db)), "alias": str(alias), "policy": pol}

    def policy_block(self, *stmts):
        out: Dict[str, Any] = {}
        for kind, path, val in stmts:
            if kind == "assign":
                _set_nested(out, path, val)
            else:  # block
                _set_nested(out, path, val)
        return out

    def assign_stmt(self, path, val):
        return ("assign", path, val)

    def block_stmt(self, path, blk):
        return ("block", path, blk)

    def path(self, *parts):
        return list(parts)

    def path_token(self, token):
        return str(token)

    def string(self, s):
        return _unquote(str(s))

    def number(self, n):
        s = str(n)
        try:
            if any(ch in s for ch in (".", "e", "E")):
                return float(s)
            return int(s)
        except Exception:
            return float(s) if "." in s else s

    def ident_value(self, ident):
        s = str(ident)
        if s.lower() == "true":
            return True
        if s.lower() == "false":
            return False
        return s

    # Arithmetic expression transformer: build simple AST tuples
    def expr_add(self, left, right):
        return ("+", ("var", str(left)), ("var", str(right)))

    def expr_sub(self, left, right):
        return ("-", ("var", str(left)), ("var", str(right)))

    def expr_mul(self, left, right):
        return ("*", ("var", str(left)), ("var", str(right)))

    def expr_div(self, left, right):
        return ("/", ("var", str(left)), ("var", str(right)))


_PARSER = Lark(_GRAMMAR, parser="lalr", propagate_positions=False, maybe_placeholders=False)


def parse_policy(text: str) -> Dict[str, Any]:
    try:
        tree = _PARSER.parse(text)
    except UnexpectedCharacters as e:
        # Provide clearer unknown character error with position
        ch = getattr(e, 'char', None)
        msg = f"Unexpected character at line {e.line}, column {e.column}"
        if ch is not None:
            msg += f": {ch!r}"
        raise ParseError(msg) from e
    except UnexpectedToken as e:
        raise ParseError(f"Unexpected token {e.token} at line {e.line}, column {e.column}") from e

    data = PolicyTransformer().transform(tree)
    # After transform, evaluate arithmetic expressions where possible
    if "policy" in data:
        data["policy"] = _resolve_expressions_in_policy(data["policy"])
    if "import" in data and isinstance(data["import"], dict) and data["import"].get("policy"):
        data["import"]["policy"] = _resolve_expressions_in_policy(data["import"]["policy"])
    return data


def _fold_left(args):
    return args[0] if args else None


def _eval_expr(node, env: Dict[str, Any]):
    if isinstance(node, (int, float)):
        return node
    if isinstance(node, tuple):
        tag = node[0]
        if tag == "var":
            name = node[1]
            if name in env and isinstance(env[name], (int, float)):
                return env[name]
            raise KeyError(name)
        if tag in {"+", "-", "*", "/"}:
            left = _eval_expr(node[1], env)
            right = _eval_expr(node[2], env)
            if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
                raise TypeError("Non-numeric operand")
            if tag == "+":
                return left + right
            if tag == "-":
                return left - right
            if tag == "*":
                return left * right
            if tag == "/":
                return left / right
    return node


def _resolve_expressions_in_policy(policy: Dict[str, Any]) -> Dict[str, Any]:
    def resolve_map(m: Dict[str, Any]):
        # resolve child maps first, then evaluate expressions with current env
        for k, v in list(m.items()):
            if isinstance(v, dict):
                resolve_map(v)
        env = {k: v for k, v in m.items() if isinstance(v, (int, float))}
        for k, v in list(m.items()):
            if isinstance(v, tuple):
                try:
                    m[k] = _eval_expr(v, env)
                except Exception:
                    m[k] = _expr_to_string(v)
    resolve_map(policy)
    return policy


def _expr_to_string(node) -> str:
    if isinstance(node, (int, float)):
        return str(node)
    if isinstance(node, tuple):
        tag = node[0]
        if tag == "var":
            return node[1]
        if tag in {"+", "-", "*", "/"}:
            return f"{_expr_to_string(node[1])} {tag} {_expr_to_string(node[2])}"
    return str(node)


if __name__ == "__main__":
    import sys, json
    data = open(sys.argv[1], "r", encoding="utf-8").read() if len(sys.argv) > 1 else sys.stdin.read()
    print(json.dumps(parse_policy(data), indent=2))
