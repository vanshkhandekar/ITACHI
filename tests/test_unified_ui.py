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
