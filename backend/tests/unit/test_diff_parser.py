import pytest

from app.diff.models import FileDiff, ParsedDiff
from app.diff.parser import DiffParseError, parse_file_patch

Row = tuple[str, str, int | None, int | None]


def rows(file: FileDiff) -> list[Row]:
    return [
        (line.kind.value, line.text, line.old_line, line.new_line)
        for hunk in file.hunks
        for line in hunk.lines
    ]


def test_numbers_added_removed_and_context_lines() -> None:
    file = parse_file_patch("a.py", "@@ -10,3 +20,4 @@ def f():\n a\n-b\n+B\n+B2\n c")

    assert rows(file) == [
        ("context", "a", 10, 20),
        ("removed", "b", 11, None),
        ("added", "B", None, 21),
        ("added", "B2", None, 22),
        ("context", "c", 12, 23),
    ]


def test_multiple_hunks_each_use_their_own_start() -> None:
    file = parse_file_patch("a.py", "@@ -1,2 +1,3 @@\n a\n+b\n c\n@@ -50,2 +51,1 @@\n x\n-y")

    assert len(file.hunks) == 2
    assert rows(file)[-2:] == [("context", "x", 50, 51), ("removed", "y", 51, None)]


def test_new_file() -> None:
    file = parse_file_patch("a.py", "@@ -0,0 +1,2 @@\n+a\n+b")

    assert rows(file) == [("added", "a", None, 1), ("added", "b", None, 2)]


def test_deleted_file_has_no_changed_new_lines() -> None:
    file = parse_file_patch("a.py", "@@ -1,2 +0,0 @@\n-a\n-b")
    diff = ParsedDiff((file,))

    assert rows(file) == [("removed", "a", 1, None), ("removed", "b", 2, None)]
    assert not any(diff.is_changed_line("a.py", line) for line in range(4))


def test_renamed_file_uses_the_new_path() -> None:
    file = parse_file_patch("new.py", "@@ -1 +1 @@\n-a\n+b", previous_path="old.py")
    diff = ParsedDiff((file,))

    assert file.previous_path == "old.py"
    assert diff.is_changed_line("new.py", 1)
    assert not diff.is_changed_line("old.py", 1)


def test_one_line_hunk_without_counts() -> None:
    file = parse_file_patch("a.py", "@@ -1 +1 @@\n-a\n+b")

    assert rows(file) == [("removed", "a", 1, None), ("added", "b", None, 1)]


def test_no_newline_note_is_not_counted_as_a_line() -> None:
    note = "\\ No newline at end of file"
    file = parse_file_patch("a.py", f"@@ -1,2 +1,2 @@\n a\n-b\n{note}\n+c\n{note}")

    assert rows(file)[-1] == ("added", "c", None, 2)
    assert len(rows(file)) == 3


def test_empty_patch_has_no_hunks() -> None:
    assert parse_file_patch("a.py", "").hunks == ()


def test_patch_may_end_with_a_newline() -> None:
    assert len(rows(parse_file_patch("a.py", "@@ -1 +1 @@\n-a\n+b\n"))) == 2


def test_code_that_looks_like_diff_syntax() -> None:
    file = parse_file_patch("a.py", "@@ -1,2 +1,2 @@\n--- a/x\n-@@ -9 +9 @@\n+++ b/x\n+@@ -9 +9 @@")

    assert [(row[0], row[1]) for row in rows(file)] == [
        ("removed", "-- a/x"),
        ("removed", "@@ -9 +9 @@"),
        ("added", "++ b/x"),
        ("added", "@@ -9 +9 @@"),
    ]


def test_unusual_line_break_characters_do_not_shift_numbers() -> None:
    file = parse_file_patch("a.py", "@@ -1,2 +1,2 @@\n a\x0cb\u2028c\n-x\n+y\r")

    assert rows(file)[0] == ("context", "a\x0cb\u2028c", 1, 1)
    assert rows(file)[-1] == ("added", "y\r", None, 2)


@pytest.mark.parametrize(
    "patch",
    [
        "not a patch",
        "@@ -1,3 +1,3 @@\n a",  # cut off
        "@@ -1,2 +1,1 @@\n a\n b",  # more new lines than promised
        "@@ -1,1 +1,1 @@\n a\n b",  # text after the hunk
        "@@ -1,2 +1,2 @@\n a\n?b",  # unknown marker
    ],
)
def test_patch_that_does_not_match_its_header_is_refused(patch: str) -> None:
    with pytest.raises(DiffParseError):
        parse_file_patch("a.py", patch)


def test_is_changed_line() -> None:
    diff = ParsedDiff((parse_file_patch("a.py", "@@ -1,2 +1,3 @@\n a\n+b\n c"),))

    assert [line for line in range(5) if diff.is_changed_line("a.py", line)] == [2]
    assert not diff.is_changed_line("other.py", 2)
