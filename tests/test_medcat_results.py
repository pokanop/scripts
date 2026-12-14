from io import StringIO

import pytest
from rich.cells import cell_len
from rich.console import Console


@pytest.mark.parametrize("width", [32, 80, 100, 180])
def test_full_search_results_at_viewport(tool_loader, monkeypatch, width):
    medcat = tool_loader("medcat")
    out = StringIO()
    monkeypatch.setattr(medcat, "console", Console(file=out, width=width))
    result = medcat.SearchResult(
        title="Golden.Collection." * 6 + "TITLEEND", source="prowlarr",
        author="Long author name " * 3 + "AUTHEND", seeders=0,
        format="Archive format " * 3 + "FMTEND",
    )
    medcat._render_search_results([result], "Query [bold]")
    lines = out.getvalue().splitlines()
    assert all(cell_len(line) <= width for line in lines)
    # Reassemble wrapped cells (or compact lines), not terminal decoration.
    if width >= 96:
        rows = [line.split('│')[1:-1] for line in lines if line.startswith('│')]
        content = '\n'.join(''.join(column) for column in zip(*rows))
    else:
        content = ''.join(lines)
    content = ''.join(content.split())
    for value in (result.title, result.author, result.format):
        assert ''.join(value.split()) in content
    assert '[bold]' in out.getvalue()
    assert '…' not in content
