import hashlib, hmac, json, os, re, secrets, signal, socket, subprocess, tempfile, threading, time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote
from urllib.request import build_opener, ProxyHandler, Request
from generate_config import outbound, config, b64

def flag(name):
    value = os.getenv(name, 'true').strip().lower()
    if value not in ('true', 'false'):
        raise SystemExit(f'Set {name} to true or false')
    return value == 'true'

AUTH_ENABLED = flag('PANEL_AUTH_ENABLED')
LOGIN_ANIMATION = flag('PANEL_LOGIN_ANIMATION')
USER = os.getenv('PANEL_USER', 'admin')
PASSWORD = os.getenv('PANEL_PASSWORD', '')
if AUTH_ENABLED and (not PASSWORD.strip() or PASSWORD == 'replace-with-long-random-password'):
    raise SystemExit('Set a strong PANEL_PASSWORD')

STATE=Path('/state/state.json'); STATE.parent.mkdir(parents=True,exist_ok=True)
LOCK=threading.RLock(); PROBE_LOCK=threading.Lock(); proc=None; active=None; results={}; job=False; last_error=''
SESSION_TTL=12*60*60
SESSION_LIMIT=256
SESSIONS={}
SESSION_LOCK=threading.Lock()
TRAFFIC_LOCK=threading.Lock()
traffic_sample=(None, 0, None)
TEST_URL='https://www.gstatic.com/generate_204'
state=json.loads(STATE.read_text()) if STATE.exists() else {'subscription':os.getenv('SUBSCRIPTION_URL',''),'servers':{},'last':None,'resume':False}

def save():
    fd,p=tempfile.mkstemp(dir=STATE.parent); os.fchmod(fd,0o600)
    with os.fdopen(fd,'w') as f: json.dump(state,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
    os.replace(p,STATE)

def add(url, servers):
    o=outbound(url); s=o['settings']; endpoint=(s.get('vnext') or s.get('servers'))[0]
    name=unquote(urlsplit(url).fragment) if not url.startswith('{') else ''
    if url.startswith('vmess://') and not name:
        try: name=json.loads(b64(url[8:])).get('ps','')
        except Exception: pass
    ident=hashlib.sha256(url.encode()).hexdigest()[:24]
    servers[ident]={'url':url,'name':name or endpoint['address'],'host':endpoint['address'],'port':endpoint['port'],'protocol':o['protocol']}
    return ident

def refresh(url):
    if urlsplit(url).scheme not in ('http','https'): raise ValueError('Subscription must be HTTP(S)')
    with build_opener(ProxyHandler({})).open(Request(url,headers={'User-Agent':'Xray-Homelab/1.0'}),timeout=15) as r: raw=r.read(2_000_001)
    if len(raw)>2_000_000: raise ValueError('Subscription too large')
    text=raw.decode('utf-8-sig').strip()
    if '://' not in text: text=b64(''.join(text.split()))
    servers={}; skipped=0
    for line in text.splitlines():
        if not line.strip(): continue
        try: add(line.strip(),servers)
        except Exception: skipped+=1
        if len(servers)>500: raise ValueError('Maximum 500 servers')
    if not servers: raise ValueError('No supported servers; existing list retained')
    with LOCK:
        for ident in (active,state['last']):
            if ident and ident not in servers and ident in state['servers']: servers[ident]=state['servers'][ident]
        state.update(subscription=url,servers=servers); save()
    return {'loaded':len(servers),'skipped':skipped}

def write_config(cfg):
    fd,path=tempfile.mkstemp(suffix='.json'); os.fchmod(fd,0o600)
    with os.fdopen(fd,'w') as f: json.dump(cfg,f)
    return path

def launch(cfg):
    path=write_config(cfg)
    try:
        if subprocess.run(['xray','run','-test','-config',path],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10).returncode: raise ValueError('Xray rejected configuration')
        p=subprocess.Popen(['xray','run','-config',path],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        time.sleep(.5)
        if p.poll() is not None: raise ValueError('Xray failed to start')
        return p
    finally: os.unlink(path)

def stop(p):
    if p and p.poll() is None:
        p.terminate()
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: p.kill(); p.wait()

def disconnect():
    global proc,active
    stop(proc); proc=None; active=None

def connect(ident):
    global proc,active,last_error
    cfg=config(outbound(state['servers'][ident]['url'])); previous=active
    # Validate before interrupting existing connection.
    path=write_config(cfg)
    try:
        if subprocess.run(['xray','run','-test','-config',path],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10).returncode: raise ValueError('Xray rejected configuration')
    finally: os.unlink(path)
    disconnect()
    try: proc=launch(cfg)
    except Exception:
        if previous:
            try: proc=launch(config(outbound(state['servers'][previous]['url']))); active=previous
            except Exception: pass
        raise
    active=ident; state['last']=ident; last_error=''; save()

def probe(ident,server):
    p=None
    try:
        cfg=config(outbound(server['url'])); cfg.pop('api',None); cfg.pop('stats',None); cfg.pop('policy',None)
        with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
        cfg['inbounds']=[{'port':port,'listen':'127.0.0.1','protocol':'http','tag':'http-proxy','settings':{}}]
        p=launch(cfg)
        r=subprocess.run(['curl','-sS','--noproxy','','-x',f'http://127.0.0.1:{port}','--max-time','8','-o','/dev/null','-w','%{http_code} %{time_total}',TEST_URL],capture_output=True,text=True,timeout=10)
        code,elapsed=r.stdout.split(); result={'ok':r.returncode==0 and code=='204','ms':round(float(elapsed)*1000)}
        if not result['ok']: result={'ok':False,'error':'HTTP probe failed'}
    except Exception: result={'ok':False,'error':'Connection failed'}
    finally: stop(p)
    with LOCK: results[ident]=result

def run_probes(items):
    global job
    try:
        for ident,server in items: probe(ident,server)
    finally:
        with LOCK: job=False

def snapshot():
    with LOCK:
        return {'servers':[{'id':i,**{k:v for k,v in s.items() if k!='url'},'result':results.get(i)} for i,s in state['servers'].items()],'active':active if proc and proc.poll() is None else None,'last':state['last'],'resume':state['resume'],'hasSubscription':bool(state['subscription']),'testing':job,'error':last_error}

def traffic_counters(process):
    global traffic_sample
    if process is None:
        return None
    with TRAFFIC_LOCK:
        sampled_process, sampled_at, counters=traffic_sample
        now=time.monotonic()
        if sampled_process is process and now-sampled_at<1:
            return counters
        counters=None
        try:
            output=subprocess.check_output(
                ['xray','api','statsquery','-server=127.0.0.1:10085','-pattern=outbound>>>proxy-out>>>traffic>>>'],
                stderr=subprocess.DEVNULL,timeout=1)
            values={item['name']:int(item.get('value',0)) for item in json.loads(output).get('stat',[])}
            prefix='outbound>>>proxy-out>>>traffic>>>'
            counters={'uplink':values.get(prefix+'uplink',0),'downlink':values.get(prefix+'downlink',0)}
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            pass
        traffic_sample=(process,time.monotonic(),counters)
        return counters

def traffic():
    with LOCK:
        process=proc if proc and proc.poll() is None else None
        ident=active if process else None
    counters=traffic_counters(process)
    with LOCK:
        if process and (proc is not process or process.poll() is not None):
            return {'active':None,'connection':None,'counters':None}
        return {'active':ident,'connection':process.pid if process else None,'counters':counters}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,data,typ='application/json',cookie=None):
        body=json.dumps(data,ensure_ascii=False).encode() if typ=='application/json' else data
        self.send_response(status)
        self.send_header('Content-Type',typ)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if cookie:
            self.send_header('Set-Cookie',cookie)
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def session_token(self):
        try:
            cookie=SimpleCookie(self.headers.get('Cookie','')).get('xray_session')
            if cookie and re.fullmatch(r'[A-Za-z0-9_-]{43}',cookie.value):
                return cookie.value
        except CookieError:
            pass
        return None

    def authenticated(self):
        if not AUTH_ENABLED:
            return True
        with SESSION_LOCK:
            return SESSIONS.get(self.session_token(),0)>time.monotonic()

    def session_cookie(self,token='',age=0):
        secure='; Secure' if self.headers.get('X-Forwarded-Proto','').lower()=='https' else ''
        return f'xray_session={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict{secure}'

    def login(self,data):
        username=str(data.get('username','')).encode()
        password=str(data.get('password','')).encode()
        if not (hmac.compare_digest(username,USER.encode()) & hmac.compare_digest(password,PASSWORD.encode())):
            return self.reply(401,{'error':'Неверный логин или пароль'})
        token=secrets.token_urlsafe(32)
        now=time.monotonic()
        with SESSION_LOCK:
            for expired in [key for key,expiry in SESSIONS.items() if expiry<=now]:
                del SESSIONS[expired]
            SESSIONS.pop(self.session_token(),None)
            if len(SESSIONS)>=SESSION_LIMIT:
                del SESSIONS[next(iter(SESSIONS))]
            SESSIONS[token]=now+SESSION_TTL
        return self.reply(200,{'ok':True,'animation':LOGIN_ANIMATION},cookie=self.session_cookie(token,SESSION_TTL))

    def do_GET(self):
        if self.path=='/health': return self.reply(200,{'ok':True})
        assets={'/':('index.html','text/html'),'/panel.css':('panel.css','text/css'),'/panel.js':('panel.js','text/javascript')}
        if self.path in assets:
            name,media=assets[self.path]
            return self.reply(200,Path(__file__).with_name(name).read_bytes(),media+'; charset=utf-8')
        if not self.authenticated(): return self.reply(401,{'error':'Требуется вход'})
        if self.path=='/api/state': return self.reply(200,{'authEnabled':AUTH_ENABLED,**snapshot()})
        if self.path=='/api/traffic': return self.reply(200,traffic())
        self.reply(404,{'error':'Not found'})

    def do_POST(self):
        global job
        if self.headers.get('X-Panel-Request')!='1' or self.headers.get('Content-Type')!='application/json': return self.reply(403,{'error':'Invalid request'})
        if not AUTH_ENABLED and self.path in ('/api/login','/api/logout'):
            return self.reply(404,{'error':'Panel authentication is disabled'})
        if self.path!='/api/login' and not self.authenticated(): return self.reply(401,{'error':'Требуется вход'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=100000: raise ValueError('Invalid request length')
            d=json.loads(self.rfile.read(n)); response={}
            if not isinstance(d,dict): raise ValueError('Invalid request')
            if self.path=='/api/login': return self.login(d)
            if self.path=='/api/logout':
                with SESSION_LOCK:
                    SESSIONS.pop(self.session_token(),None)
                return self.reply(200,{'ok':True},cookie=self.session_cookie())
            if self.path=='/api/subscription': response=refresh(d.get('url') or state['subscription'])
            else:
                with LOCK:
                    if self.path=='/api/connect': connect(d['id'])
                    elif self.path=='/api/disconnect': disconnect()
                    elif self.path=='/api/resume': state['resume']=d.get('enabled') is True; save()
                    elif self.path=='/api/probe':
                        if job: raise ValueError('Probe already running')
                        items=list(state['servers'].items()) if not d.get('id') else [(d['id'],state['servers'][d['id']])]
                        for i,_ in items: results.pop(i,None)
                        job=True; threading.Thread(target=run_probes,args=(items,),daemon=True).start()
                    else: return self.reply(404,{'error':'Not found'})
            self.reply(200,response)
        except Exception as e: self.reply(400,{'error':str(e) if isinstance(e,ValueError) and type(e) is ValueError else 'Operation failed; check subscription/configuration'})

if __name__=='__main__':
    if not state['servers'] and os.getenv('VPN_URL'):
        try: state['last']=add(os.environ['VPN_URL'],state['servers']); save()
        except Exception: print('Unsupported VPN_URL')
    if state['subscription'] and not state['servers']:
        try: refresh(state['subscription'])
        except Exception: print('Initial subscription fetch failed')
    if state['resume'] and state['last']:
        try: connect(state['last'])
        except Exception: last_error='Restore failed'
    metrics=subprocess.Popen(['python3', '/metrics.py'])
    def shutdown(*_):
        disconnect(); stop(metrics); raise SystemExit(0)
    signal.signal(signal.SIGTERM,shutdown); signal.signal(signal.SIGINT,shutdown)
    ThreadingHTTPServer(('0.0.0.0',8084),Handler).serve_forever()
