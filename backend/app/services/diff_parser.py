"""Git diff parsing and analysis service."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class FileDiff:
    """Represents changes to a single file in a diff."""

    file_path: str
    old_path: str | None = None
    status: str = "modified"  # added, modified, deleted, renamed
    additions: int = 0
    deletions: int = 0
    hunks: list[dict] = field(default_factory=list)


@dataclass
class ParsedDiff:
    """Structured representation of a complete git diff."""

    files: list[FileDiff] = field(default_factory=list)
    total_additions: int = 0
    total_deletions: int = 0
    total_files_changed: int = 0


class DiffParser:
    """Parses unified diff format into structured data."""

    _DIFF_HEADER = re.compile(r"^diff --git a/(.*) b/(.*)$")
    _HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)?$")

    def parse(self, raw_diff: str) -> ParsedDiff:
        """Parse a raw unified diff string into structured data."""
        if not raw_diff or not raw_diff.strip():
            return ParsedDiff()

        files: list[FileDiff] = []
        current_file: FileDiff | None = None
        current_hunk: dict | None = None

        for line in raw_diff.split("\n"):
            # New file header
            header_match = self._DIFF_HEADER.match(line)
            if header_match:
                if current_file is not None:
                    files.append(current_file)
                old_path = header_match.group(1)
                new_path = header_match.group(2)
                current_file = FileDiff(file_path=new_path, old_path=old_path)
                current_hunk = None
                continue

            if current_file is None:
                continue

            # Detect file status from ---/+++ lines
            if line.startswith("--- /dev/null"):
                current_file.status = "added"
                continue
            if line.startswith("+++ /dev/null"):
                current_file.status = "deleted"
                continue
            if line.startswith("---") or line.startswith("+++"):
                continue

            # Hunk header
            hunk_match = self._HUNK_HEADER.match(line)
            if hunk_match:
                current_hunk = {
                    "old_start": int(hunk_match.group(1)),
                    "old_count": int(hunk_match.group(2) or 1),
                    "new_start": int(hunk_match.group(3)),
                    "new_count": int(hunk_match.group(4) or 1),
                    "header": (hunk_match.group(5) or "").strip(),
                    "lines": [],
                }
                current_file.hunks.append(current_hunk)
                continue

            # Diff content lines
            if current_hunk is not None:
                if line.startswith("+"):
                    current_file.additions += 1
                    current_hunk["lines"].append({"type": "add", "content": line[1:]})
                elif line.startswith("-"):
                    current_file.deletions += 1
                    current_hunk["lines"].append({"type": "remove", "content": line[1:]})
                elif line.startswith(" "):
                    current_hunk["lines"].append({"type": "context", "content": line[1:]})

        # Don't forget the last file
        if current_file is not None:
            files.append(current_file)

        total_add = sum(f.additions for f in files)
        total_del = sum(f.deletions for f in files)

        return ParsedDiff(
            files=files,
            total_additions=total_add,
            total_deletions=total_del,
            total_files_changed=len(files),
        )

    def extract_changed_lines(self, file_diff: FileDiff) -> dict[str, list[int]]:
        """Extract the specific line numbers that were added or removed."""
        added: list[int] = []
        removed: list[int] = []

        for hunk in file_diff.hunks:
            new_line = hunk["new_start"]
            old_line = hunk["old_start"]
            for line_info in hunk["lines"]:
                if line_info["type"] == "add":
                    added.append(new_line)
                    new_line += 1
                elif line_info["type"] == "remove":
                    removed.append(old_line)
                    old_line += 1
                else:  # context
                    new_line += 1
                    old_line += 1

        return {"added": added, "removed": removed}

    def get_affected_file_paths(self, parsed_diff: ParsedDiff) -> list[str]:
        """Get a list of all file paths affected by the diff."""
        return [f.file_path for f in parsed_diff.files]
