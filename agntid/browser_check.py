"""Headless layout check with labeled fixture API responses, using the installed Chrome.
No personal Chrome profile or sign-ins are accessed. Run outside socket-restricted sandboxes.
"""
import subprocess,tempfile,json,re
from pathlib import Path
from .server import ROOT

def check(snapshot):
    chrome=Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    if not chrome.exists(): return {'status':'NOT_RUN','reason':'Chrome is not installed at the default macOS path'}
    output=ROOT/'.runtime'/'browser-check';output.mkdir(parents=True,exist_ok=True)
    html=(ROOT/'web'/'index.html').read_text()
    css=(ROOT/'web'/'style.css').read_text();js=(ROOT/'web'/'app.js').read_text()
    fixture={'identity':'operator','gateway':'local'}
    selected=next((c['id'] for c in reversed(snapshot['cases']) if c['state']=='AWAITING_APPROVAL'),snapshot['cases'][-1]['id'] if snapshot['cases'] else None)
    setup=('sessionStorage.setItem("agntid-token","browser-fixture-only");window.fetch=async(url)=>({ok:true,json:async()=>url==="/api/session"?'+json.dumps(fixture)+':'+json.dumps(snapshot)+'});')
    check_js=('setTimeout(()=>{'+('selected='+json.dumps(selected)+';renderCase();' if selected else '')+
        'const r={width:innerWidth,scroll:document.documentElement.scrollWidth,workspaceVisible:!document.querySelector("#workspace").hidden};'
        'const marker=document.createElement("pre");marker.id="layout-verification";marker.textContent="AGNTID_LAYOUT_RESULT "+JSON.stringify(r);document.body.appendChild(marker);},500);')
    html=html.replace('<link rel="stylesheet" href="/style.css">','<style>'+css+'</style>').replace('<script src="/app.js" defer></script>','')
    html=html.replace('</body>','<script>'+setup.replace('</',r'<\/')+'</script><script>'+js+'</script><script>'+check_js+'</script></body>')
    results=[]
    with tempfile.TemporaryDirectory(prefix='agntid-browser-') as folder:
        page=Path(folder)/'fixture.html';page.write_text(html)
        for width in (1440,390):
            profile=Path(folder)/('profile-'+str(width))
            command=[str(chrome),'--headless','--disable-gpu','--no-first-run','--no-default-browser-check','--disable-background-networking','--hide-scrollbars','--force-device-scale-factor=1','--user-data-dir='+str(profile),'--window-size='+str(width)+',1100','--virtual-time-budget=2000','--dump-dom','--screenshot='+str(output/('dashboard-'+str(width)+'.png')),page.as_uri()]
            result=subprocess.run(command,capture_output=True,text=True,timeout=45)
            match=re.search(r'AGNTID_LAYOUT_RESULT (\{[^<]*\})',result.stdout)
            if result.returncode or not match: raise RuntimeError('Chrome layout check failed at '+str(width)+'px')
            layout=json.loads(match.group(1))
            if layout['width']!=width:
                return {'status':'NOT_FULLY_VERIFIED','reason':'Chrome viewport did not match requested mobile width; use the Playwright script','requested_width':width,'observed':layout}
            assert layout['workspaceVisible'],layout
            assert layout['scroll']<=layout['width'],layout
            results.append(layout)
    return {'status':'PASS','mode':'Fixture-rendered browser layout; network/model checks are separate','layouts':results,'screenshots':str(output)}
