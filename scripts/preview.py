"""Browser smoke test with synthetic data. Use --capture to refresh the screenshots."""

import http.server
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
HOST = """<!doctype html><meta charset="utf-8"><title>Pending</title>
<style>body{margin:0}iframe{border:0;display:block;width:100vw;height:100vh}</style>
<iframe src="/board"></iframe><script>
const frame = document.querySelector('iframe');
const [theme,lang,phase] = location.search.slice(1).split(',');
if (phase==="running" || phase==="blocked") frame.style.width="320px";
const cn = lang === 'zh';
let ticket, sent = false;
const row = {id:'demo', title:cn?'为离线地图添加缓存':'Cache offline maps',
    mode:'plan',stage:'execute',state:phase,updated:1716201000,attempt:2,
    model:'GPT-6.3-Astra', effort:'persistent', access:'network', thread:'example-demo7241',
    note: phase==='passed'?(cn?'已核对缓存策略，六项测试通过。':'Cache reviewed. All six tests passed.') : ''};
window.addEventListener('message', e=>{
  const m=e.data;
  if(e.source!==frame.contentWindow || m.id==null) return;
  let result={};
  if(m.method==='ui/initialize') result={protocolVersion:m.params.protocolVersion,
    hostInfo:{name:'demo',version:'1'},hostContext:{theme,locale:lang,displayMode:'inline'},
    hostCapabilities:{serverTools:{},message:{text:{}}}};
  if(m.method==='tools/call'){
    const name=m.params.name;
    if(name==='hgd_prepare_handoff')ticket=m.params.arguments;
    const data={
      hgd_workbench_models:{models:[
        {id:'demo',label:'GPT-6.3-Astra',efforts:['low','high','persistent'],defaultEffort:'low'},
        {id:'second',label:'Example',efforts:['low','high'],defaultEffort:'high'}],default:'demo'},
      hgd_workbench_status:{current:sent?row:null,recent:[row]},
      hgd_prepare_handoff:{id:ticket?.id}
    }[name];
    result={content:[{type:'text',text:JSON.stringify(data)}],structuredContent:data};
  }
  if(m.method==='ui/message') sent=true;
  frame.contentWindow.postMessage({jsonrpc:'2.0',id:m.id,result},'*');
});
let clicked=false;
const timer=setInterval(()=>{
  const d=frame.contentDocument, el=id=>d.getElementById(id);
  if(!el('model') || el('model').disabled)return;
  if(!clicked){
    if(!el('access').disabled)throw Error('Discussion must be read-only');
    d.querySelector('input[value="plan"]').click();
    if(el('access').value!=='network')throw Error('Wrong default');
    const change=(name,value)=>{el(name).value=value;el(name).dispatchEvent(new Event('change'));};
    change('effort','persistent');
    change('model','second');
    if(el('effort').value!=='high'||el('effort').querySelector('[value=persistent]'))throw Error('Wrong levels');
    change('model','demo');
    if(el('effort').value!=='persistent')throw Error('Forgot persistent');
    el('instruction').value='demo';
    clicked=true;el('dispatch').click();return;
  }
  if(sent && !el('current').hidden && el('phase').textContent){
    const ok=ticket.effort==='persistent' && ticket.access==='network' && ticket.mode==='plan'
      && d.documentElement.lang.startsWith(lang)
      && d.documentElement.scrollWidth<=frame.clientWidth
      && el('celebrate').hidden===(phase!=='passed')
      && (phase!=='running'||el('bridge').dataset.owner==='codex')
      && (phase!=='review'||el('bridge').dataset.owner==='gemini');
    document.title=ok?'PASS':'FAIL '+d.documentElement.lang+' '+d.documentElement.scrollWidth;
    clearInterval(timer);
  }
},80);
</script>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/board":
            body = (ROOT / "plugin/board.html").read_bytes()
        else:
            body = HOST.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html;charset=utf-8")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    browser = os.getenv("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium")
    with http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), Handler
    ) as srv, tempfile.TemporaryDirectory() as temp:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        for theme, lang, phase, width in [
            ("dark", "zh", "review", 472),
            ("light", "en", "passed", 472),
            ("dark", "en", "running", 320),
            ("light", "zh", "blocked", 320),
        ]:
            url = f"http://127.0.0.1:{srv.server_port}/?{theme},{lang},{phase}"
            args = [
                browser,
                "--headless",
                "--no-first-run",
                "--disable-gpu",
                "--disable-background-networking",
                "--user-data-dir=" + temp,
                "--virtual-time-budget=1700",
                "--dump-dom",
                f"--window-size={width},1040",
                "--lang=" + lang,
            ]
            if "--capture" in sys.argv and width == 472:
                args.append("--screenshot=" + str(ROOT / "docs" / (theme + ".png")))
            run = subprocess.run(args + [url], capture_output=True, timeout=25, check=True)
            print(theme, lang, phase, run.stdout[:100])
            assert b"<title>PASS</title>" in run.stdout
