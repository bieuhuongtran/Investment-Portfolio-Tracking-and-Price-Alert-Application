"""Loopback-only demo for the TV1 dev stack. No tokens or passwords on disk."""
import json, os, re, subprocess, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import quote

ROOT = Path(__file__).parent
HOST = '127.0.0.1:5174'
API = 'https://paba16xct9.execute-api.us-east-1.amazonaws.com/dev'
COGNITO = 'https://cognito-idp.us-east-1.amazonaws.com/'
CLIENT = os.getenv('TEST_CLIENT_ID','').strip()

def aws(*args):
    result = subprocess.run(['aws','cognito-idp',*args,'--region','us-east-1','--output','json','--no-cli-pager'],
                            capture_output=True, check=True, timeout=20)
    return json.loads(result.stdout)

def find_client():
    global CLIENT
    if not CLIENT:
        pools = aws('list-user-pools','--max-results','60')['UserPools']
        pool, = [p['Id'] for p in pools if p['Name']=='TV1-PortfolioUsers']
        apps = aws('list-user-pool-clients','--user-pool-id',pool)['UserPoolClients']
        CLIENT, = [a['ClientId'] for a in apps if a['ClientName']=='TV1-PortfolioSmokeTest']
    return CLIENT

class Strict(HTTPRedirectHandler):
    def redirect_request(self,*args): return None

def remote(url, headers, data=None):
    req = Request(url, None if data is None else json.dumps(data).encode(), headers)
    try:
        with build_opener(Strict).open(req,timeout=32) as res:
            return res.status, json.load(res)
    except HTTPError as exc:
        try: obj=json.loads(exc.read())
        except ValueError: obj={}
        return exc.code, obj

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,obj):
        html = isinstance(obj,bytes)
        body = obj if html else json.dumps(obj).encode()
        self.send_response(status)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.headers.get('Host')==HOST and self.path=='/':
            return self.reply(200,(ROOT/'index.html').read_bytes())
        self.reply(404,{})
    def do_POST(self):
        if (self.headers.get('Host')!=HOST or self.headers.get('Origin')!='http://'+HOST
                or self.headers.get('Content-Type')!='application/json'):
            return self.reply(403,{})
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<16000: raise ValueError
            d=json.loads(self.rfile.read(size))
            if not isinstance(d,dict): raise ValueError
            if self.path=='/login':
                try: client=find_client()
                except (OSError, subprocess.SubprocessError, ValueError, KeyError):
                    return self.reply(503,{'error':'Không tìm thấy SmokeTest. Kiểm tra phiên Learner Lab hoặc đặt TEST_CLIENT_ID theo README.'})
                code,out=remote(COGNITO,{'Content-Type':'application/x-amz-json-1.1','X-Amz-Target':'AWSCognitoIdentityProviderService.InitiateAuth'},
                    {'ClientId':client,'AuthFlow':'USER_PASSWORD_AUTH','AuthParameters':{'USERNAME':d['user'],'PASSWORD':d['password']}})
                token=out.get('AuthenticationResult',{}).get('IdToken')
                if not token: return self.reply(401,{'error':out.get('message') or out.get('ChallengeName') or 'Đăng nhập thất bại'})
                return self.reply(200,{'token':token})
            token=self.headers.get('Authorization','')
            if not token: return self.reply(401,{})
            route={'/list':'/portfolios','/create':'/portfolios','/trade':'/transactions'}.get(self.path)
            if self.path in ('/pnl','/transactions','/performance'):
                if not re.fullmatch(r'[a-zA-Z0-9_-]+',d['id']): raise ValueError
                route='/portfolios/'+quote(d['id'])+self.path
            if not route: return self.reply(404,{})
            code,out=remote(API+route,{'Authorization':token,'Content-Type':'application/json'},d if self.path in ('/create','/trade') else None)
            self.reply(code,out)
        except (OSError,URLError,TimeoutError):
            self.reply(502,{'error':'Mất kết nối AWS. Tải lại và kiểm tra lịch sử trước khi gửi lại.'})
        except (ValueError,TypeError,KeyError):
            self.reply(400,{'error':'Kiểm tra dữ liệu hoặc mã danh mục.'})

if __name__=='__main__':
    if not (ROOT/'index.html').is_file():
        raise SystemExit('Extract the entire ZIP before running start.cmd.')
    try:
        server=ThreadingHTTPServer(('127.0.0.1',5174),Handler)
    except OSError:
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    HOST='127.0.0.1:'+str(server.server_port)
    with server:
        print('TV1 Portfolio | http://'+HOST+' | Ctrl+C to stop',flush=True)
        try:
            webbrowser.open('http://'+HOST)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
