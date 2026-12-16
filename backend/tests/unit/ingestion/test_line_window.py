import pytest

from app.ingestion.chunkers._windows import line_windows, split_lines
from app.ingestion.chunkers.line_window import LineWindowChunker, markdown_sections
from tests.unit.ingestion.conftest import MakeFile


def test_line_windows_overlap_steps_by_size_minus_overlap() -> None:
    assert line_windows(1, 20, 8, 2) == [(1, 8), (7, 14), (13, 20)]


def test_line_windows_short_range_is_single_window() -> None:
    assert line_windows(5, 7, 8, 2) == [(5, 7)]


@pytest.mark.parametrize("overlap", [8, 50])
def test_line_windows_overlap_not_smaller_than_size_still_terminates(overlap: int) -> None:
    windows = line_windows(1, 5, 3, overlap)
    assert windows[0] == (1, 3)
    assert windows[-1][1] == 5
    assert len(windows) == 3


def test_split_lines_only_on_newline_and_strips_cr() -> None:
    assert split_lines("a\r\nb\x0cc\n") == ["a", "b\x0cc"]


def test_line_window_chunker_numbers_lines_from_one(make_file: MakeFile) -> None:
    text = "\n".join(f"line {i}" for i in range(1, 21))
    chunks = LineWindowChunker(8, 2)(make_file("notes.txt"), text)
    assert [(c.start_line, c.end_line) for c in chunks] == [(1, 8), (7, 14), (13, 20)]
    assert chunks[0].kind == "text"
    assert chunks[0].content.splitlines()[0] == "# path: notes.txt"
    assert chunks[0].content.splitlines()[1] == "line 1"


def test_line_window_chunker_empty_text_has_no_chunks(make_file: MakeFile) -> None:
    assert LineWindowChunker(8, 2)(make_file("a.txt"), "  \n\n") == []


def test_line_window_chunker_code_fallback_keeps_language(make_file: MakeFile) -> None:
    chunks = LineWindowChunker(8, 2)(make_file("main.rs", "rust"), "fn main() {}\n")
    assert chunks[0].kind == "code"
    assert chunks[0].language == "rust"
    assert chunks[0].content.startswith("// path: main.rs")


def test_markdown_sections_split_on_headings_not_in_fences() -> None:
    lines = ["intro", "# Setup", "run it", "```", "# not a heading", "```", "## Usage", "use it"]
    assert markdown_sections(lines) == [(1, 1, None), (2, 6, "Setup"), (7, 8, "Usage")]


def test_markdown_chunks_carry_heading_as_symbol(make_file: MakeFile) -> None:
    text = "# Title\nhello\n## Install\npip install x\n"
    chunks = LineWindowChunker(8, 2)(make_file("docs/guide.md"), text)
    assert [(c.symbol, c.start_line, c.end_line) for c in chunks] == [
        ("Title", 1, 2),
        ("Install", 3, 4),
    ]
    assert chunks[0].content.startswith("<!-- path: docs/guide.md | symbol: Title -->")
