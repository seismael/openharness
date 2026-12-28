"""Strict zero-dependency YAML subset parser for OpenHarness profiles and personas.

Uses PyYAML (`yaml.safe_load`) when available, and otherwise parses nested
indentation-based YAML mappings, block lists, flow lists/mappings, quoted
strings, and scalars deterministically with explicit line-numbered syntax
errors. Eliminates silent top-level regex fallbacks when PyYAML is absent.
"""

from __future__ import annotations

import json
import re
from typing import Any


class YamlSyntaxError(ValueError):
    """Raised when a YAML document contains malformed syntax or indentation."""


def _strip_inline_comment(raw: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(raw):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double and (idx == 0 or raw[idx - 1].isspace()):
            return raw[:idx].rstrip()
    if in_single or in_double:
        raise YamlSyntaxError(f"Unterminated quote in value: {raw!r}")
    return raw.rstrip()


def _split_key_value(content: str, line_no: int) -> tuple[str, str]:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(content):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif (
            ch == ":"
            and not in_single
            and not in_double
            and (idx + 1 == len(content) or content[idx + 1].isspace())
        ):
            key_raw = content[:idx].strip()
            if not key_raw:
                raise YamlSyntaxError(f"Line {line_no}: empty mapping key")
            key = _parse_scalar(key_raw, line_no)
            if not isinstance(key, str):
                key = str(key)
            rest = _strip_inline_comment(content[idx + 1 :].strip())
            return key, rest
    raise YamlSyntaxError(f"Line {line_no}: expected 'key: value' mapping entry, got {content!r}")


def _parse_flow(text: str, line_no: int) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        parts = _split_flow_items(inner, line_no)
        return [_parse_scalar(part.strip(), line_no) for part in parts]
    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
        if not inner:
            return {}
        result: dict[str, Any] = {}
        for part in _split_flow_items(inner, line_no):
            k, v = _split_key_value(part.strip(), line_no)
            result[k] = _parse_scalar(v, line_no) if v else None
        return result
    raise YamlSyntaxError(f"Line {line_no}: malformed flow collection {text!r}")


def _split_flow_items(inner: str, line_no: int) -> list[str]:
    items: list[str] = []
    buf: list[str] = []
    depth = 0
    in_single = False
    in_double = False
    escaped = False
    for ch in inner:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_double:
            buf.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
        elif not in_single and not in_double:
            if ch in "[{":
                depth += 1
                buf.append(ch)
            elif ch in "]}":
                depth -= 1
                if depth < 0:
                    raise YamlSyntaxError(f"Line {line_no}: unbalanced brackets in flow item")
                buf.append(ch)
            elif ch == "," and depth == 0:
                piece = "".join(buf).strip()
                if piece:
                    items.append(piece)
                buf = []
            else:
                buf.append(ch)
        else:
            buf.append(ch)
    if depth != 0 or in_single or in_double:
        raise YamlSyntaxError(f"Line {line_no}: unclosed flow collection or string")
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _parse_scalar(raw: str, line_no: int) -> Any:
    if not raw:
        return None
    if (raw.startswith("[") and raw.endswith("]")) or (raw.startswith("{") and raw.endswith("}")):
        return _parse_flow(raw, line_no)
    if raw.startswith('"'):
        if not raw.endswith('"') or len(raw) < 2:
            raise YamlSyntaxError(f"Line {line_no}: unterminated double-quoted string")
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise YamlSyntaxError(f"Line {line_no}: invalid double-quoted string: {exc}") from exc
    if raw.startswith("'"):
        if not raw.endswith("'") or len(raw) < 2:
            raise YamlSyntaxError(f"Line {line_no}: unterminated single-quoted string")
        return raw[1:-1].replace("''", "'")
    lowered = raw.lower()
    if lowered in {"null", "~"}:
        return None
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if re.fullmatch(r"[-+]?\d+", raw):
        return int(raw)
    if re.fullmatch(r"[-+]?(?:\d+\.\d*|\.\d+)(?:[eE][-+]?\d+)?", raw):
        return float(raw)
    return raw


def _preprocess(text: str) -> list[tuple[int, int, str]]:
    lines: list[tuple[int, int, str]] = []
    for idx, raw_line in enumerate(text.splitlines(), start=1):
        if "\t" in raw_line[: len(raw_line) - len(raw_line.lstrip())]:
            raise YamlSyntaxError(f"Line {idx}: tabs are not permitted for YAML indentation")
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#") or stripped in {"---", "..."}:
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        cleaned = _strip_inline_comment(raw_line[indent:])
        if cleaned:
            lines.append((idx, indent, cleaned))
    return lines


def _collect_multiline_block(
    lines: list[tuple[int, int, str]],
    start: int,
    parent_indent: int,
    folded: bool,
) -> tuple[str, int]:
    chunks: list[str] = []
    idx = start
    block_indent: int | None = None
    while idx < len(lines):
        _, indent, content = lines[idx]
        if indent <= parent_indent:
            break
        if block_indent is None:
            block_indent = indent
        pad = " " * max(0, indent - block_indent)
        chunks.append(pad + content)
        idx += 1
    sep = " " if folded else "\n"
    return sep.join(chunks), idx


def _parse_block(
    lines: list[tuple[int, int, str]],
    start: int,
    expected_indent: int,
) -> tuple[Any, int]:
    if start >= len(lines):
        return None, start
    _, first_indent, first_content = lines[start]
    if first_indent < expected_indent:
        return None, start
    if first_indent > expected_indent:
        raise YamlSyntaxError(
            f"Line {lines[start][0]}: unexpected indentation ({first_indent} > {expected_indent})"
        )
    if first_content == "-" or first_content.startswith("- "):
        return _parse_sequence(lines, start, expected_indent)
    return _parse_mapping(lines, start, expected_indent)


def _parse_sequence(
    lines: list[tuple[int, int, str]],
    start: int,
    seq_indent: int,
) -> tuple[list[Any], int]:
    items: list[Any] = []
    idx = start
    while idx < len(lines):
        line_no, indent, content = lines[idx]
        if indent < seq_indent:
            break
        if indent > seq_indent:
            raise YamlSyntaxError(
                f"Line {line_no}: unexpected indentation inside sequence ({indent} != {seq_indent})"
            )
        if not (content == "-" or content.startswith("- ")):
            break
        rest = content[1:].strip()
        idx += 1
        if not rest:
            if idx < len(lines) and lines[idx][1] > seq_indent:
                child, idx = _parse_block(lines, idx, lines[idx][1])
                items.append(child)
            else:
                items.append(None)
            continue
        # Inline mapping inside sequence item: `- id: foo`
        has_colon = False
        try:
            k, v = _split_key_value(rest, line_no)
            has_colon = True
        except YamlSyntaxError:
            k, v = "", ""
        if has_colon:
            item_indent = indent + 2
            entry: dict[str, Any] = {}
            if v in {"|", ">", "|-", ">-"}:
                text_val, idx = _collect_multiline_block(
                    lines, idx, indent, folded=v.startswith(">")
                )
                entry[k] = text_val
            elif v:
                entry[k] = _parse_scalar(v, line_no)
            elif idx < len(lines) and lines[idx][1] > item_indent:
                nested, idx = _parse_block(lines, idx, lines[idx][1])
                entry[k] = nested
            else:
                entry[k] = None
            if idx < len(lines) and lines[idx][1] >= item_indent:
                extra_indent = lines[idx][1]
                more, idx = _parse_mapping(lines, idx, extra_indent)
                for mk, mv in more.items():
                    if mk in entry:
                        raise YamlSyntaxError(f"Line {line_no}: duplicate mapping key {mk!r}")
                    entry[mk] = mv
            items.append(entry)
        else:
            items.append(_parse_scalar(rest, line_no))
    return items, idx


def _parse_mapping(
    lines: list[tuple[int, int, str]],
    start: int,
    map_indent: int,
) -> tuple[dict[str, Any], int]:
    mapping: dict[str, Any] = {}
    idx = start
    while idx < len(lines):
        line_no, indent, content = lines[idx]
        if indent < map_indent:
            break
        if indent > map_indent:
            raise YamlSyntaxError(
                f"Line {line_no}: unexpected indentation inside mapping ({indent} != {map_indent})"
            )
        if content == "-" or content.startswith("- "):
            raise YamlSyntaxError(
                f"Line {line_no}: sequence item found at mapping level without parent key"
            )
        key, rest = _split_key_value(content, line_no)
        if key in mapping:
            raise YamlSyntaxError(f"Line {line_no}: duplicate mapping key {key!r}")
        idx += 1
        if rest in {"|", ">", "|-", ">-"}:
            block_val, idx = _collect_multiline_block(
                lines, idx, map_indent, folded=rest.startswith(">")
            )
            mapping[key] = block_val
        elif rest:
            mapping[key] = _parse_scalar(rest, line_no)
        else:
            if idx < len(lines) and lines[idx][1] > map_indent:
                child_indent = lines[idx][1]
                child, idx = _parse_block(lines, idx, child_indent)
                mapping[key] = child
            else:
                mapping[key] = None
    return mapping, idx


def loads_stdlib(text: str) -> Any:
    """Parse a YAML document strictly using only the Python standard library."""
    lines = _preprocess(text)
    if not lines:
        return None
    value, idx = _parse_block(lines, 0, lines[0][1])
    if idx < len(lines):
        line_no, indent, content = lines[idx]
        raise YamlSyntaxError(
            f"Line {line_no}: trailing unparsed YAML content at indent {indent}: {content!r}"
        )
    return value


def loads(text: str) -> Any:
    """Parse YAML using PyYAML when installed, falling back to strict stdlib parser."""
    try:
        import yaml as _pyyaml  # type: ignore[import-untyped]
    except ImportError:
        return loads_stdlib(text)
    try:
        return _pyyaml.safe_load(text)
    except Exception as exc:
        raise YamlSyntaxError(str(exc)) from exc
