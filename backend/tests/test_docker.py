"""The public server only gets the files that the Dockerfile names."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def test_every_example_reaches_the_public_server():
    text = (ROOT / "Dockerfile").read_text()
    missing = [f.name for f in (ROOT / "data").glob("sample_*.csv") if f"data/{f.name}" not in text]
    assert not missing
    assert "funnel" not in text  # private visits stay out
