"""Syntax-aware chunker: one chunk per top-level function/class, per method inside a class, and
per run of module-level code between definitions. Comments directly above a definition stay
with it. Oversized definitions are split into line windows that keep the symbol.

Unsupported languages, files that fail to parse cleanly and grammars that can't be loaded fall
back to the ``line_window`` chunker."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import tree_sitter_language_pack as language_pack
from tree_sitter import Language, Node, Parser

from app.ingestion.chunkers._windows import split_lines, windowed_chunks
from app.ingestion.interfaces import Chunker, SourceFile, chunkers
from app.schemas.chunk import ChunkDraft

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Grammar:
    """Node types that matter for chunking one language."""

    definitions: frozenset[str]  # named top-level units chunked whole
    containers: frozenset[str]  # classes: members in ``methods`` become their own chunks
    methods: frozenset[str]
    wrappers: frozenset[str]  # decorators / export statements around a definition
    variables: frozenset[str]  # `const f = () => ...` counts as a definition named f
    function_values: frozenset[str]
    comments: frozenset[str] = frozenset({"comment"})


_JS_WRAPPERS = frozenset({"export_statement"})
_JS_VARIABLES = frozenset({"lexical_declaration", "variable_declaration"})
_JS_FUNCTION_VALUES = frozenset(
    {"arrow_function", "function_expression", "function", "generator_function"}
)
_JS_FUNCTIONS = frozenset({"function_declaration", "generator_function_declaration"})
_JS_CLASSES = frozenset({"class_declaration", "class"})

JAVASCRIPT = Grammar(
    definitions=_JS_FUNCTIONS,
    containers=_JS_CLASSES,
    methods=frozenset({"method_definition"}),
    wrappers=_JS_WRAPPERS,
    variables=_JS_VARIABLES,
    function_values=_JS_FUNCTION_VALUES,
)
TYPESCRIPT = Grammar(
    definitions=_JS_FUNCTIONS
    | {"interface_declaration", "type_alias_declaration", "enum_declaration"},
    containers=_JS_CLASSES | {"abstract_class_declaration"},
    methods=frozenset({"method_definition"}),
    wrappers=_JS_WRAPPERS,
    variables=_JS_VARIABLES,
    function_values=_JS_FUNCTION_VALUES,
)
GRAMMARS: dict[str, Grammar] = {
    "python": Grammar(
        definitions=frozenset({"function_definition"}),
        containers=frozenset({"class_definition"}),
        methods=frozenset({"function_definition"}),
        wrappers=frozenset({"decorated_definition"}),
        variables=frozenset(),
        function_values=frozenset(),
    ),
    "javascript": JAVASCRIPT,
    "typescript": TYPESCRIPT,
    "tsx": TYPESCRIPT,
    "go": Grammar(
        definitions=frozenset({"function_declaration", "method_declaration", "type_declaration"}),
        containers=frozenset(),
        methods=frozenset(),
        wrappers=frozenset(),
        variables=frozenset(),
        function_values=frozenset(),
    ),
    "java": Grammar(
        definitions=frozenset({"interface_declaration", "enum_declaration", "record_declaration"}),
        containers=frozenset({"class_declaration"}),
        methods=frozenset({"method_declaration", "constructor_declaration"}),
        wrappers=frozenset(),
        variables=frozenset(),
        function_values=frozenset(),
        comments=frozenset({"line_comment", "block_comment"}),
    ),
}


@dataclass(frozen=True)
class Segment:
    start: int
    end: int
    symbol: str | None  # None = module-level code
    node: Node | None = None  # the definition node, for splitting classes


def node_lines(node: Node) -> tuple[int, int]:
    """1-based inclusive line range; a node ending at column 0 ends on the previous line."""
    start = node.start_point.row + 1
    end = node.end_point.row + (0 if node.end_point.column == 0 else 1)
    return start, max(start, end)


def _text(node: Node | None) -> str | None:
    if node is None or node.text is None:
        return None
    return node.text.decode("utf-8", errors="replace")


def _unwrap(node: Node, grammar: Grammar) -> Node:
    """The definition inside a decorator/export wrapper (the wrapper's lines are kept)."""
    if node.type not in grammar.wrappers:
        return node
    inner = node.child_by_field_name("definition") or node.child_by_field_name("declaration")
    if inner is not None:
        return inner
    for child in node.named_children:
        if child.type in grammar.definitions | grammar.containers | grammar.variables:
            return child
    return node


def _go_receiver_type(node: Node) -> str | None:
    receiver = node.child_by_field_name("receiver")
    stack = [receiver] if receiver is not None else []
    while stack:
        current = stack.pop()
        if current.type == "type_identifier":
            return _text(current)
        stack.extend(reversed(current.named_children))
    return None


def definition_name(node: Node, grammar: Grammar) -> str | None:
    """Symbol name of a definition node, or None if the node is not a definition."""
    if node.type in grammar.variables:
        for declarator in node.named_children:
            value = declarator.child_by_field_name("value")
            if value is not None and value.type in grammar.function_values:
                return _text(declarator.child_by_field_name("name"))
        return None
    if node.type not in grammar.definitions | grammar.containers:
        return None
    if node.type == "type_declaration":  # Go: `type X struct {...}`
        spec = next((c for c in node.named_children if c.type == "type_spec"), None)
        return _text(spec.child_by_field_name("name")) if spec else "type"
    name = _text(node.child_by_field_name("name")) or "default"
    if node.type == "method_declaration" and (receiver := _go_receiver_type(node)):
        return f"{receiver}.{name}"
    return name


def group_segments(items: list[tuple[Node, str | None]], grammar: Grammar) -> list[Segment]:
    """Turn ``(node, symbol)`` items into segments. Comments directly above a definition join
    it; runs of everything else between definitions become one module segment."""
    segments: list[Segment] = []
    pending: list[tuple[int, int, bool]] = []  # (start, end, is_comment) not yet placed

    def flush() -> None:
        if pending:
            segments.append(Segment(pending[0][0], pending[-1][1], None))
            pending.clear()

    for node, symbol in items:
        start, end = node_lines(node)
        if symbol is None:
            pending.append((start, end, node.type in grammar.comments))
            continue
        while pending and pending[-1][2] and pending[-1][1] + 1 == start:
            start = pending.pop()[0]
        flush()
        segments.append(Segment(start, end, symbol, _unwrap(node, grammar)))
    flush()
    return segments


def _class_segments(outer: Segment, name: str, grammar: Grammar) -> list[Segment]:
    """Methods become ``Class.method`` segments; everything else in the class is ``Class``."""
    body = outer.node.child_by_field_name("body") if outer.node else None
    if body is None:
        return [outer]
    members: list[tuple[Node, str | None]] = []
    for member in body.named_children:
        inner = _unwrap(member, grammar)
        method_name = _text(inner.child_by_field_name("name"))
        is_method = inner.type in grammar.methods and method_name is not None
        members.append((member, f"{name}.{method_name}" if is_method else None))
    if not any(symbol for _, symbol in members):
        return [outer]
    segments: list[Segment] = []
    cursor = outer.start
    for segment in group_segments(members, grammar):
        if segment.symbol is None:
            continue
        if segment.start > cursor:
            segments.append(Segment(cursor, segment.start - 1, name))
        segments.append(segment)
        cursor = segment.end + 1
    if cursor <= outer.end:
        segments.append(Segment(cursor, outer.end, name))
    return segments


def segment_tree(root: Node, grammar: Grammar) -> list[Segment]:
    items = [
        (child, definition_name(_unwrap(child, grammar), grammar)) for child in root.named_children
    ]
    segments: list[Segment] = []
    for segment in group_segments(items, grammar):
        if segment.symbol and segment.node is not None and segment.node.type in grammar.containers:
            segments.extend(_class_segments(segment, segment.symbol, grammar))
        else:
            segments.append(segment)
    return segments


class TreeSitterChunker:
    def __init__(self, max_lines: int, overlap: int, fallback: Chunker) -> None:
        self._max_lines = max_lines
        self._overlap = overlap
        self._fallback = fallback
        self._languages: dict[str, Language | None] = {}

    def _language(self, name: str) -> Language | None:
        if name not in self._languages:
            try:
                self._languages[name] = language_pack.get_language(name)  # type: ignore[arg-type,unused-ignore]
            except language_pack.Error as exc:
                logger.warning(
                    "tree-sitter grammar unavailable; using line windows",
                    extra={"language": name, "error": str(exc)},
                )
                self._languages[name] = None
        return self._languages[name]

    def __call__(self, file: SourceFile, text: str) -> list[ChunkDraft]:
        grammar = GRAMMARS.get(file.language or "")
        language = self._language(file.language) if grammar and file.language else None
        if grammar is None or language is None:
            return self._fallback(file, text)
        tree = Parser(language).parse(text.encode("utf-8"))
        if tree.root_node.has_error:
            logger.debug("parse errors; using line windows", extra={"file_path": file.path})
            return self._fallback(file, text)
        lines = split_lines(text)
        chunks: list[ChunkDraft] = []
        for segment in segment_tree(tree.root_node, grammar):
            chunks.extend(
                windowed_chunks(
                    file,
                    lines,
                    segment.start,
                    min(segment.end, len(lines)),
                    symbol=segment.symbol,
                    kind="code",
                    max_lines=self._max_lines,
                    overlap=self._overlap,
                )
            )
        return chunks


@chunkers.register("treesitter")
def build(container: Container) -> Chunker:
    settings = container.settings
    fallback = chunkers.build("line_window", container)
    return TreeSitterChunker(settings.chunk_max_lines, settings.chunk_overlap_lines, fallback)
