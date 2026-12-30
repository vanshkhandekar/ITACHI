from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_cinematic_assets_wired():
    html=(ROOT/'static/index.html').read_text()
    assert 'cinematic.css' in html and 'cinematic.js' in html and 'commandCenter' in html
    assert 'bb-flow' in html and 'PROGRAM' in html
    js=(ROOT/'static/cinematic.js').read_text()
    assert '/api/status' in js and 'not reported' in js  # real state, no fake numbers
    assert 'Black Goku' not in html and 'Black Goku' not in js
def test_mini_context_menu():
    mini=(ROOT/'static/mini.html').read_text()
    for label in ['Open ITACHI','Start Voice','Switch Sharingan','Pause Assistant','Exit']:
        assert label in mini
    assert 'contextmenu' in mini
def test_version_060():
    assert '__version__ = "0.6.2"' in (ROOT/'app/__init__.py').read_text()
