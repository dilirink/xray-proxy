import os, json, base64, sys
from urllib.parse import urlsplit, parse_qsl, unquote

def b64(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4)).decode()

def stream(q, default_security='none'):
    net = q.get('type') or 'tcp'
    net = {'splithttp':'xhttp','raw':'tcp','mkcp':'kcp'}.get(net,net)
    sec = q.get('security') or default_security
    s = {'network':net,'security':sec}
    if sec == 'reality':
        key = q.get('pbk') or q.get('password')
        if not key: raise ValueError('REALITY requires pbk')
        s['realitySettings'] = {'password':key,'serverName':q.get('sni',''),'fingerprint':q.get('fp') or 'chrome','shortId':q.get('sid',''),'spiderX':q.get('spx','')}
        if q.get('pqv'): s['realitySettings']['mldsa65Verify'] = q['pqv']
    elif sec == 'tls':
        t = {'allowInsecure':False}
        for a,b in [('sni','serverName'),('fp','fingerprint')]:
            if q.get(a): t[b]=q[a]
        if q.get('alpn'): t['alpn']=q['alpn'].split(',')
        s['tlsSettings']=t
    elif sec != 'none': raise ValueError('Unsupported security')
    path=q.get('path') or '/'; host=q.get('host','')
    if net=='xhttp':
        extra=json.loads(q.get('extra') or '{}')
        if not isinstance(extra,dict): raise ValueError('XHTTP extra must be an object')
        mode=q.get('mode') or extra.pop('mode','auto')
        extra.pop('mode',None)
        for k in ('xPaddingBytes','x_padding_bytes'):
            if q.get(k): extra['xPaddingBytes']=q[k]
        x={'path':path,'host':host,'mode':mode}
        if extra: x['extra']=extra
        s['xhttpSettings']=x
    elif net=='ws': s['wsSettings']={'path':path, **({'headers':{'Host':host}} if host else {})}
    elif net=='grpc': s['grpcSettings']={'serviceName':q.get('serviceName',''),'authority':q.get('authority',''),'multiMode':q.get('mode')=='multi'}
    elif net=='httpupgrade': s['httpupgradeSettings']={'path':path,'host':host}
    elif net=='tcp':
        if q.get('headerType')=='http': s['tcpSettings']={'header':{'type':'http','request':{'path':path.split(','),'headers':{'Host':host.split(',')} if host else {}}}}
    elif net=='kcp':
        k={'header':{'type':q.get('headerType','none')}}
        if q.get('seed'): k['seed']=q['seed']
        s['kcpSettings']=k
    else: raise ValueError('Unsupported transport; use native outbound JSON')
    return s

def outbound(url):
    if url.startswith('{'):
        o=json.loads(url)
        if not isinstance(o,dict) or not o.get('protocol'): raise ValueError('Expected native Xray outbound object')
        o['tag']='proxy-out'; return o
    u=urlsplit(url); p=u.scheme.lower(); q=dict(parse_qsl(u.query,keep_blank_values=True))
    if p=='vmess' and '@' not in u.netloc:
        v=json.loads(b64(url.split('://',1)[1].split('#',1)[0]))
        host=v['add']; port=int(v['port']); q={**v,'type':v.get('net','tcp'),'security':v.get('tls') or 'none','headerType':v.get('type','none')}
        if q['type']=='grpc': q['serviceName']=v.get('path','')
        settings={'vnext':[{'address':host,'port':port,'users':[{'id':v['id'],'alterId':int(v.get('aid') or 0),'security':v.get('scy') or 'auto'}]}]}
    elif p=='ss':
        raw=url.split('://',1)[1].split('#',1)[0].split('?',1)[0].rstrip('/')
        if '@' not in raw: raw=b64(raw)
        cred, hp=raw.rsplit('@',1); cred=unquote(cred)
        if ':' not in cred: cred=b64(cred)
        method,password=cred.split(':',1); endpoint=urlsplit('ss://'+hp)
        if q.get('plugin'): raise ValueError('Shadowsocks plugins not supported')
        settings={'servers':[{'address':endpoint.hostname,'port':endpoint.port,'method':method,'password':password}]}; p='shadowsocks'
    else:
        host=u.hostname; port=u.port; user=unquote(u.username or ''); password=unquote(u.password or '')
        if not host or not port: raise ValueError('Host and port required')
        if p=='vless':
            if not user: raise ValueError('VLESS id required')
            settings={'vnext':[{'address':host,'port':port,'users':[{'id':user,'encryption':q.get('encryption') or 'none','flow':q.get('flow','')}]}]}
        elif p=='trojan':
            if not user: raise ValueError('Trojan password required')
            settings={'servers':[{'address':host,'port':port,'password':user}]}
        elif p in ('socks','socks5','socks5h','http','https'):
            if p=='https': q.setdefault('security','tls')
            p='socks' if p.startswith('socks') else 'http'
            server={'address':host,'port':port}
            if user: server['users']=[{'user':user,'pass':password}]
            settings={'servers':[server]}
        else: raise ValueError('Unsupported URL scheme; use native outbound JSON')
    return {'tag':'proxy-out','protocol':p,'settings':settings,'streamSettings':stream(q,'tls' if p=='trojan' else 'none'),'mux':{'enabled':False}}

def config(o):
    return {'log':{'loglevel':os.getenv('XRAY_LOG_LEVEL','warning')},'stats':{},'api':{'tag':'api','listen':'127.0.0.1:10085','services':['StatsService']},'policy':{'system':{k:True for k in ('statsInboundUplink','statsInboundDownlink','statsOutboundUplink','statsOutboundDownlink')}},'inbounds':[{'port':10809,'listen':'0.0.0.0','protocol':'http','settings':{},'tag':'http-proxy'},{'port':10810,'listen':'0.0.0.0','protocol':'socks','settings':{'auth':'noauth','udp':True},'tag':'socks-proxy'}],'outbounds':[o],'routing':{'domainStrategy':'AsIs','rules':[{'type':'field','inboundTag':['http-proxy','socks-proxy'],'outboundTag':'proxy-out'}]}}

if __name__=='__main__':
    try:
        url=(os.getenv('VPN_URL') or os.getenv('VLESS_URL') or '').strip()
        if not url: raise ValueError('VPN_URL is empty')
        o=outbound(url)
        with open('/etc/xray/config.json','w') as f: json.dump(config(o),f,indent=2)
        print('[runner] Config generated:',o['protocol'],o.get('streamSettings',{}).get('network','native'),flush=True)
    except Exception as e:
        print('[runner] Invalid or unsupported VPN_URL:',type(e).__name__,file=sys.stderr)
        sys.exit(1)
