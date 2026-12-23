"""Use the header of a CSV file as context, because the label is not on the same line."""

import re

DELIMITERS = (",", "\t", ";", "|")
CSV_SUFFIXES = (".csv", ".tsv")
_LABEL = re.compile(r"\s*\"?[A-Za-z_][\w .()/-]{0,60}\"?\s*")


def cells(line: str, delimiter: str) -> list[tuple[int, int]]:
    """The start and end of every cell. A delimiter inside double quotes does not count."""
    found, start, quoted = [], 0, False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == delimiter and not quoted:
            found.append((start, index))
            start = index + 1
    return [*found, (start, len(line))]


class Header:
    """The column names of a CSV file."""

    def __init__(self, names: list[str], delimiter: str) -> None:
        self.names = names
        self.delimiter = delimiter

    @classmethod
    def read(cls, line: str) -> "Header | None":
        """Return a header if the line looks like one: at least two cells, all of them names."""
        for delimiter in DELIMITERS:
            names = [line[start:end] for start, end in cells(line, delimiter)]
            if len(names) > 1 and all(_LABEL.fullmatch(name) for name in names):
                return cls(names, delimiter)
        return None

    def split(self, line: str) -> list[tuple[str, int, int]] | None:
        """(column name, start, end) for each cell, or None if the row has a different shape."""
        found = cells(line, self.delimiter)
        if len(found) != len(self.names):
            return None
        return [(name, *cell) for name, cell in zip(self.names, found, strict=True)]
