import pytest
from app.agent import safe_eval
from app.rag import chunk_text


def test_chunking_overlap():
    text = " ".join(str(i) for i in range(500))
    chunks = chunk_text(text, size=100, overlap=20)
    assert len(chunks) > 1
    assert chunks[0].split()[-20:] == chunks[1].split()[:20]


def test_calculator():
    assert safe_eval("(12.5 * 4) / 2") == 25
    with pytest.raises(Exception):
        safe_eval("__import__('os').system('ls')")
