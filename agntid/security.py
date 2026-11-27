import secrets, json, os, hmac, hashlib, time, base64
from pathlib import Path
from .store import canonical
from .tools import Context, Denied

class Auth:
    def __init__(self,path):
        p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists(): self.keys=json.loads(p.read_text())
        else:
            self.keys={role:secrets.token_urlsafe(32) for role in ('operator','reviewer-one','reviewer-two','mcp-signing')}
            fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            with os.fdopen(fd,'w') as f: json.dump(self.keys,f)
        os.chmod(p,0o600)
    def identity(self,header):
        if not header.startswith('Bearer '): raise Denied('Login token required')
        token=header[7:]
        for role,key in self.keys.items():
            if role!='mcp-signing' and hmac.compare_digest(key,token): return role
        raise Denied('Invalid login token')
    def capability(self,context):
        body=base64.urlsafe_b64encode(canonical({'case_id':context.case_id,'agent':context.agent,'expires':int(time.time())+300}).encode()).decode()
        signature=hmac.new(self.keys['mcp-signing'].encode(),body.encode(),hashlib.sha256).hexdigest()
        return body+'.'+signature
    def context(self,capability):
        try:
            body,sig=capability.split('.')
            expected=hmac.new(self.keys['mcp-signing'].encode(),body.encode(),hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig,expected): raise ValueError()
            value=json.loads(base64.urlsafe_b64decode(body))
            if value['expires']<time.time() or value['agent'] not in ('Intake','Policy','Resolution'): raise ValueError()
            return Context(value['case_id'],value['agent'])
        except (ValueError,KeyError,TypeError): raise Denied('Valid case-bound tool capability required')
