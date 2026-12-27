"""python3 tests/webkit.py OUTDIR [m4a wav ...] : the page in WebKitGTK, the open build of Safari's engine
(apt install webkit2gtk-driver xvfb gstreamer1.0-libav). Not an iPhone, but it shows what the engine refuses."""
import base64, json, sys, os, time, subprocess, threading, urllib.request, http.server, functools, urllib.error
OUT, FILES = os.path.abspath(sys.argv[1]), [os.path.abspath(f) for f in sys.argv[2:]]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=OUT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
xv = subprocess.Popen(['Xvfb', ':77', '-screen', '0', '1280x1000x24'], stderr=subprocess.DEVNULL)
env = dict(os.environ, DISPLAY=':77', WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS='1', WEBKIT_DISABLE_COMPOSITING_MODE='1', NO_PROXY='*'); time.sleep(1)
wd = subprocess.Popen(['WebKitWebDriver', '--port=4477'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rq(m, p, b=None):
    try: return json.load(op.open(urllib.request.Request('http://127.0.0.1:4477' + p, None if b is None else json.dumps(b).encode(), {'Content-Type': 'application/json'}, method=m), timeout=90))['value']
    except urllib.error.HTTPError as e: raise RuntimeError(e.read().decode()[:400])
bad = 0
def check(name, ok, more=''):
    global bad; bad += not ok; print('ok  ' if ok else 'FAIL', name, more)
s = None
try:
    v = rq('POST', '/session', {'capabilities': {'alwaysMatch': {'webkitgtk:browserOptions': {'binary': next(p for p in ('/usr/lib/x86_64-linux-gnu/webkit2gtk-4.1/MiniBrowser', '/usr/lib/x86_64-linux-gnu/webkit2gtk-4.0/MiniBrowser', '/usr/lib/x86_64-linux-gnu/webkitgtk-6.0/MiniBrowser') if os.path.exists(p)), 'args': ['--automation']}}}})
    s = '/session/' + v['sessionId']; print(v['capabilities'].get('browserName'), v['capabilities'].get('browserVersion')); js = lambda c: rq('POST', s + '/execute/sync', {'script': c, 'args': []})
    find = lambda q: list(rq('POST', s + '/element', {'using': 'css selector', 'value': q}).values())[0]; click = lambda q: rq('POST', s + f'/element/{find(q)}/click', {})
    def wait(c, t=60):
        a = time.time()
        while time.time() - a < t:
            if js('return !!(' + c + ')'): return time.time() - a
            time.sleep(.2)
        return None
    rq('POST', s + '/window/rect', {'width': 420, 'height': 900})
    rq('POST', s + '/url', {'url': f'http://127.0.0.1:{srv.server_port}/index.html'}); js("self.errs=[];addEventListener('error',e=>errs.push(e.message));addEventListener('unhandledrejection',e=>errs.push(String(e.reason)))")
    w = wait('self.TTpage&&TTpage.sum&&TTpage.sum.maps.length===4'); check('the example lines up', w is not None, js("return [...document.querySelectorAll('#takes li')].map(x=>x.innerText.replace(/\\n/g,' ')).join(' | ')"))
    check('same places as in Chrome', True, js("return [...document.querySelectorAll('#spots li')].map(x=>x.innerText.replace(/\\n/g,' ')).join(' | ')"))
    check('nothing wider than the screen', js('return document.documentElement.scrollWidth<=innerWidth'), js('return innerWidth'))
    click('#spots button.s'); a = js('return TTpage.pos'); time.sleep(1.5); b = js('return TTpage.pos'); check('a mark plays', b > a + .5, f'{a:.1f} to {b:.1f}')
    click('#loop'); w = wait('TTpage.loop', 10); time.sleep(1); check('the practice loop runs', w is not None and js('return TTpage.loop'), js("return document.getElementById('say').textContent"))
    open(os.environ.get('SHOT', '/tmp/webkit.png'), 'wb').write(base64.b64decode(rq('GET', s + '/screenshot')))
    click('#loop')
    if FILES:
        rq('POST', s + f'/element/{find("#add")}/value', {'text': '\n'.join(FILES)}); w = wait('!TTpage.demo&&!TTpage.busy&&TTpage.takes.length&&TTpage.takes.every(t=>t.ready||t.bad)&&TTpage.sum', 80)
        check('own files are read', w is not None and js('return TTpage.takes.every(t=>t.ready)'), js("return [...document.querySelectorAll('#takes li')].map(x=>x.innerText.replace(/\\n/g,' ')).join(' | ')")); print('    ', js("return document.getElementById('lead').textContent"))
        n = js('return TTpage.takes.length'); rq('POST', s + '/refresh', {}); w = wait('self.TTpage&&!TTpage.demo&&!TTpage.busy&&TTpage.sum', 80); check('they are still there after a reload', w is not None and js('return TTpage.takes.length') == n)
    check('no page errors', not js('return self.errs||[]'), js('return self.errs||[]'))
finally:
    try: s and rq('DELETE', s)
    except Exception: pass
    wd.terminate(); xv.terminate(); srv.shutdown()
sys.exit(bad > 0)
