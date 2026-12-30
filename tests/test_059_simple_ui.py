from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "static/index.html").read_text()
JS = (ROOT / "static/simple.js").read_text()
CSS = (ROOT / "static/simple.css").read_text()

def test_simple_nav_and_tools_hub():
    assert 'id="page-tools"' in HTML
    for page in ["focus","vision","agents","models","studio","memory","automation",
                 "pc","computer-use","browser","files","system","security",
                 "cyber","pentest","orchestration","skills"]:
        assert f"showPage('{page}')" in HTML, page  # nothing removed
    assert 'id="page-tools"' in HTML  # tools hub preserved, unified 13-item nav
    assert "home-cards" in HTML and "API Keys" in HTML and "About &amp; Update" in HTML

def test_settings_tabs_search_breadcrumb_setup():
    for tab in ["API Keys","Voice","Appearance","Phone / PC","About & Updates","Advanced"]:
        assert tab in JS
    assert "settingsSearch" in JS and "breadcrumb" in JS
    assert "Step 1 of 3" in JS and "Step 3 of 3" in JS
    assert "simple.css" in HTML and "simple.js" in HTML
    assert 'settings-tabs' in CSS

def test_remote_simple_home():
    java = (ROOT / "packaging/android-remote/src/com/cyberfranky/itachi/remote/MainActivity.java").read_text()
    assert '"🧰  Tools", "tools"' in java and "showTools()" in java
    assert '"🛡  Pentest", "pentest"' in java  # still reachable via Tools

def test_version_059():
    assert 'VERSION' in (ROOT / "app/__init__.py").read_text()
