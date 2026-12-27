#!/usr/bin/env python3
"""AST Slicer - Zero-dependency semantic code extraction tool.

Extracts targeted functions, methods, or classes from source files to prevent
ingesting entire multi-hundred-line files into LLM context.
Supports Python (native AST) and polyglot fallback (regex-based).
"""

import argparse
import ast
import json
import re
import sys
from pathlib import Path

MAX_SLICE_BYTES = 2500
POLYGLOT_DECL = re.compile(
    r"^\s*(?:export\s+)?(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?"
    r"(class|struct|enum|interface|trait|type|fn|func|function|def)\s+([A-Za-z_][A-Za-z0-9_]*)\b"
)


def _slice_node(lines: list[str], file_path: str, symbol: str, kind: str, node: ast.AST) -> dict:
    start_line = getattr(node, "lineno", 1)
    end_line = getattr(node, "end_lineno", start_line)
    sliced_lines = lines[start_line - 1 : end_line]
    return {
        "file": file_path,
        "symbol": symbol,
        "kind": kind,
        "start_line": start_line,
        "end_line": end_line,
        "total_lines": len(sliced_lines),
        "code": "\n".join(sliced_lines),
    }


def extract_python_symbol(source_text: str, file_path: str, target_symbol: str) -> dict | None:
    try:
        tree = ast.parse(source_text, filename=file_path)
    except SyntaxError:
        return None

    lines = source_text.splitlines()
    if "." in target_symbol:
        cls_name, meth_name = target_symbol.split(".", 1)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == cls_name:
                for child in node.body:
                    if (
                        isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and child.name == meth_name
                    ):
                        return _slice_node(lines, file_path, target_symbol, "method", child)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and (
            node.name == target_symbol
        ):
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            return _slice_node(lines, file_path, target_symbol, kind, node)

    return None


def list_python_symbols(source_text: str, file_path: str) -> list[dict]:
    try:
        tree = ast.parse(source_text, filename=file_path)
    except SyntaxError:
        return []

    symbols = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            symbols.append(
                {
                    "symbol": node.name,
                    "kind": kind,
                    "start_line": node.lineno,
                    "end_line": getattr(node, "end_lineno", node.lineno),
                }
            )
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        symbols.append(
                            {
                                "symbol": f"{node.name}.{child.name}",
                                "kind": "method",
                                "start_line": child.lineno,
                                "end_line": getattr(child, "end_lineno", child.lineno),
                            }
                        )
    return symbols


def _find_block_end(lines: list[str], start_line: int) -> int:
    end_line = len(lines)
    brace_depth = 0
    started_braces = False
    for j in range(start_line - 1, len(lines)):
        line = lines[j]
        brace_depth += line.count("{") - line.count("}")
        if "{" in line:
            started_braces = True
        if started_braces and brace_depth <= 0:
            end_line = j + 1
            break
        if not started_braces and j == start_line - 1 and line.rstrip().endswith(";"):
            end_line = j + 1
            break
        if (
            not started_braces
            and j > start_line - 1
            and line.strip()
            and not line.startswith((" ", "\t"))
        ):
            end_line = j
            break
    return end_line


def list_polyglot_symbols(source_text: str) -> list[dict]:
    lines = source_text.splitlines()
    symbols = []
    for i, line in enumerate(lines):
        match = POLYGLOT_DECL.search(line)
        if match:
            raw_kind, sym_name = match.group(1), match.group(2)
            kind = "function" if raw_kind in ("fn", "func", "function", "def") else raw_kind
            start_line = i + 1
            end_line = _find_block_end(lines, start_line)
            symbols.append(
                {
                    "symbol": sym_name,
                    "kind": kind,
                    "start_line": start_line,
                    "end_line": end_line,
                }
            )
    return symbols


def extract_polyglot_symbol(source_text: str, file_path: str, target_symbol: str) -> dict | None:
    lines = source_text.splitlines()
    pattern = re.compile(
        rf"(?:class|struct|enum|interface|trait|type|def|fn|func|function|pub\s+fn)\s+{re.escape(target_symbol)}\b"
    )

    start_line = None
    for i, line in enumerate(lines):
        if pattern.search(line):
            start_line = i + 1
            break

    if start_line is None:
        return None

    end_line = _find_block_end(lines, start_line)
    sliced_lines = lines[start_line - 1 : end_line]
    return {
        "file": file_path,
        "symbol": target_symbol,
        "kind": "symbol",
        "start_line": start_line,
        "end_line": end_line,
        "total_lines": len(sliced_lines),
        "code": "\n".join(sliced_lines),
    }


def _bound_payload(payload: dict, max_bytes: int) -> dict:
    if max_bytes <= 0:
        return payload
    encoded = json.dumps(payload, indent=2).encode("utf-8")
    if len(encoded) <= max_bytes:
        return payload
    bounded = dict(payload)
    bounded["truncated"] = True
    if "code" in bounded and isinstance(bounded["code"], str):
        code_lines = bounded["code"].splitlines()
        start = int(bounded.get("start_line", 1))
        end = int(bounded.get("end_line", start))
        bounded["shown_end_line"] = end
        bounded["next_range"] = f"{end + 1}-{end}"
        while code_lines and len(json.dumps(bounded, indent=2).encode("utf-8")) > max_bytes:
            code_lines.pop()
            bounded["code"] = "\n".join(code_lines)
            shown = len(code_lines)
            bounded["shown_end_line"] = start + max(shown - 1, 0)
            bounded["next_range"] = f"{start + shown}-{end}"
    elif "symbols" in bounded and isinstance(bounded["symbols"], list):
        syms = list(bounded["symbols"])
        while syms and len(json.dumps(bounded, indent=2).encode("utf-8")) > max_bytes:
            syms.pop()
            bounded["symbols"] = syms
    return bounded


def slice_symbol(
    file_path: Path,
    target_symbol: str | None = None,
    list_symbols: bool = False,
    max_bytes: int = MAX_SLICE_BYTES,
) -> dict:
    if not file_path.exists():
        return {"error": f"File not found: {file_path}"}

    try:
        source_text = file_path.read_text(encoding="utf-8")
    except Exception as e:
        return {"error": f"Failed to read {file_path}: {e}"}

    file_str = str(file_path)

    if list_symbols:
        if file_str.endswith(".py"):
            syms = list_python_symbols(source_text, file_str)
        else:
            syms = list_polyglot_symbols(source_text)
        return _bound_payload({"file": file_str, "symbols": syms}, max_bytes)

    if not target_symbol:
        return {"error": "Target symbol required when not listing"}

    res = None
    if file_str.endswith(".py"):
        res = extract_python_symbol(source_text, file_str, target_symbol)

    if res is None:
        res = extract_polyglot_symbol(source_text, file_str, target_symbol)

    if res is None:
        return {"error": f"Symbol '{target_symbol}' not found in {file_str}"}

    return _bound_payload(res, max_bytes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="Path to source file")
    parser.add_argument(
        "symbol", nargs="?", default=None, help="Symbol name (function, class, Class.method)"
    )
    parser.add_argument("--list", action="store_true", help="List all symbols in file")
    parser.add_argument(
        "--raw", action="store_true", help="Print raw code directly instead of JSON"
    )
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=MAX_SLICE_BYTES,
        help="Maximum output byte budget (default: 2500; 0 for unlimited)",
    )
    args = parser.parse_args(argv)

    result = slice_symbol(args.file.resolve(), args.symbol, args.list, max_bytes=args.max_bytes)

    if "error" in result:
        print(f"Error: {result['error']}", file=sys.stderr)
        return 1

    if args.raw and "code" in result:
        print(result["code"])
    else:
        print(json.dumps(result, indent=2))

    return 0


if __name__ == "__main__":
    sys.exit(main())
