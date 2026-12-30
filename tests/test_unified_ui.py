from pathlib import Path
R=Path(__file__).resolve().parents[1]
def test_palette_and_sidebar():
 css=(R/'static/cinematic.css').read_text(); html=(R/'static/index.html').read_text()
 for v in ['#070707','#0d0b0c','#141012','#e50922','#ff263f','#650a18','#f4f0f0','#a49a9d','--itachi-sidebar-width:176px']:
  assert v in css
 for label in ['Dashboard','AI Chat','Voice Assistant','Cybersecurity','Hardcore Lab','AI Agents','PC Control','Browser Agent','Files & Knowledge','Memory','System Monitor','Provider Manager','Settings']:
  assert label in html
def test_hero_bottom_and_mini_menu():
 html=(R/'static/index.html').read_text(); mini=(R/'static/mini.html').read_text(); js=(R/'static/unified.js').read_text()
 assert 'mangekyouCanvas' in html and 'bottom-chat' in html and '/api/status' in js
 for label in ['Open ITACHI','Start Voice','Quick AI Chat','Cybersecurity','Active Task','Emergency Stop','Exit ITACHI']:
  assert label in mini
 assert '/api/computer-use/emergency-stop' in mini
def test_phase1_artwork_and_eye_states():
 html=(R/'static/index.html').read_text(); js=(R/'static/unified.js').read_text(); css=(R/'static/cinematic.css').read_text()
 art=R/'static/assets/itachi-hero.webp'
 assert art.exists() and art.stat().st_size>50000
 assert '/static/assets/itachi-hero.webp' in html and 'eyeStateLabel' in html
 for st in ['idle','listening','thinking','speaking','error']:
  assert st in js
 assert 'hero-art' in css and 'overflow-y:auto' in css
def test_mangekyou_redesign_artwork():
 html=(R/'static/index.html').read_text(); js=(R/'static/unified.js').read_text()
 for f in ['static/assets/mangekyou.png','static/assets/mangekyou.webp','companion-go/assets/mangekyou.png']:
  p=R/f; assert p.exists() and p.stat().st_size>50000, f
 assert '/static/assets/mangekyou.png' in html and 'mangekyou.png' in js
 # layer-wise animation, not whole-eye spinner
 assert 'micro sway' in js and 'tick ring' in js
 go=(R/'companion-go/floating_eye_linux.go').read_text()
 assert 'go:embed assets/mangekyou.png' in go and 'hover' in go

def test_mangekyou_clean_vector_geometry():
 # user-approved reference direction: connected pinwheel, flat, exact 120s
 svg=(R/'static/assets/mangekyou.svg').read_text()
 gen=(R/'scripts/make_mangekyou.py').read_text()
 assert svg.count('<path')==3 and '#E50922' in svg
 assert '(0, 120, 240)' in gen and 'blade_points' in gen
 # dashboard/sidebar/favicon/floating eye all use identical artwork bytes
 assert (R/'static/assets/mangekyou.png').read_bytes()==(R/'companion-go/assets/mangekyou.png').read_bytes()
