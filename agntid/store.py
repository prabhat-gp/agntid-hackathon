import sqlite3, json, hashlib, uuid, time
from contextlib import contextmanager
from pathlib import Path

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',',':'), ensure_ascii=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS transactions(utr TEXT PRIMARY KEY,customer_id TEXT NOT NULL,payee_vpa TEXT,amount_paise INTEGER,txn_type TEXT,status TEXT,reversal_status TEXT,txn_date TEXT,failure_evidence TEXT,reversed_on TEXT,compensation_paid_paise INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS profiles(vpa TEXT PRIMARY KEY,created_on TEXT,txn_count_24h INTEGER,unique_payers_24h INTEGER,linked_complaints INTEGER,is_merchant INTEGER,signal_timestamp TEXT,is_blocked INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY,customer_id TEXT,complaint TEXT,mode TEXT,today TEXT,state TEXT,data TEXT,request_key TEXT UNIQUE,updated REAL);
            CREATE TABLE IF NOT EXISTS approvals(case_id TEXT,reviewer TEXT,action_hash TEXT,expires REAL,PRIMARY KEY(case_id,reviewer));
            CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,case_id TEXT UNIQUE,action_hash TEXT,action TEXT,result TEXT,created REAL);
            CREATE TABLE IF NOT EXISTS entries(id TEXT PRIMARY KEY,receipt_id TEXT,utr TEXT,kind TEXT,amount_paise INTEGER,UNIQUE(utr,kind));
            CREATE TABLE IF NOT EXISTS escalations(id TEXT PRIMARY KEY,case_id TEXT UNIQUE,utr TEXT,reason TEXT,created REAL,external_submission INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,case_id TEXT,payload TEXT,prev_hash TEXT,hash TEXT,created REAL);
            ''')
            if not db.execute('SELECT 1 FROM transactions LIMIT 1').fetchone(): self.seed(db)
    @contextmanager
    def db(self, write=False):
        db=sqlite3.connect(self.path, timeout=20)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            if write: db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except Exception:
            db.rollback(); raise
        finally: db.close()
    def seed(self, db):
        rows=[
          ('412398765011','rahul','amit.v@okhdfcbank',200000,'P2P','DEEMED','NONE','2026-09-30','NOT_CREDITED',None,0),
          ('412398765022','neha','rajutea@paytm',4000,'P2M','PENDING','REVERSED','2026-10-02','MISSING_MERCHANT_CONFIRMATION','2026-10-02',0),
          ('412398765023','neha','rajutea@paytm',4000,'P2M','SUCCESS','NONE','2026-10-02','NONE',None,0),
          ('412398765034','priya','ramesh.kr@okaxis',1500000,'P2P','SUCCESS','NONE','2026-10-01','NONE',None,0),
          ('412398765045','sandeep','quickcash.deals7@ybl',800000,'P2P_COLLECT','SUCCESS','NONE','2026-10-03','NONE',None,0),
          ('412398765056','kavya','arjun.d@oksbi',50000,'P2P','SUCCESS','NONE','2026-10-02','NONE',None,0),
          ('412398765067','vikram','freshmart@okaxis',125000,'P2M','SUCCESS','NONE','2026-10-02','NONE',None,0),
          ('412398765078','anjali','rohan.g@okicici',300000,'P2P','FAILED','REVERSED','2026-10-01','NOT_CREDITED','2026-10-02',0)]
        db.executemany('INSERT INTO transactions VALUES (?,?,?,?,?,?,?,?,?,?,?)',rows)
        for r in rows:
            vpa=r[2]; scam='quickcash' in vpa; merchant=r[4]=='P2M'
            db.execute('INSERT OR IGNORE INTO profiles VALUES (?,?,?,?,?,?,?,0)',
                (vpa,'2026-09-30' if scam else '2021-04-12',46 if scam else 3,41 if scam else 2,6 if scam else 0,int(merchant),'2026-10-10T10:00:00+05:30'))
    def reset_sandbox(self):
        """Restore the fictional ledger (transactions, profiles) and clear money movements, so each demo scenario starts
        clean. Shared SQLite file: the standalone tool server sees the same reset. Cases and the audit chain are kept."""
        with self.db(True) as db:
            for table in ('entries','receipts','escalations','approvals','profiles','transactions'): db.execute('DELETE FROM '+table)
            self.seed(db)
            self.event(db,'sandbox',{'stage':'Operator','sandbox_reset':True})
    def event(self, db, case_id, payload):
        prev=db.execute('SELECT hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
        prev=prev[0] if prev else '0'*64
        created=time.time(); body=canonical({'case_id':case_id,'payload':payload,'created':created})
        hash_=hashlib.sha256((prev+body).encode()).hexdigest()
        db.execute('INSERT INTO events(case_id,payload,prev_hash,hash,created) VALUES (?,?,?,?,?)',(case_id,canonical(payload),prev,hash_,created))
    def create(self, customer, complaint, mode, today, request_key):
        fingerprint=digest({'customer':customer,'complaint':complaint,'mode':mode,'today':today})
        with self.db(True) as db:
            old=db.execute('SELECT * FROM cases WHERE request_key=?',(request_key,)).fetchone()
            if old:
                if old['customer_id']!=customer or digest({'customer':old['customer_id'],'complaint':old['complaint'],'mode':old['mode'],'today':old['today']})!=fingerprint: raise ValueError('Idempotency key conflicts with another request')
                return old['id'],False
            id_=str(uuid.uuid4())
            db.execute('INSERT INTO cases VALUES (?,?,?,?,?,?,?,?,?)',(id_,customer,complaint,mode,today,'NEW','{}',request_key,time.time()))
            self.event(db,id_,{'stage':'Master','state':'NEW','mode':mode})
            return id_,True
    def case(self, id_, db=None):
        if db is None:
            with self.db() as conn: return self.case(id_,conn)
        row=db.execute('SELECT * FROM cases WHERE id=?',(id_,)).fetchone()
        if not row: raise ValueError('Case not found')
        out=dict(row); out['data']=json.loads(out['data']); return out
    def update(self, id_, state, data, stage='Master'):
        with self.db(True) as db:
            db.execute('UPDATE cases SET state=?,data=?,updated=? WHERE id=?',(state,canonical(data),time.time(),id_))
            self.event(db,id_,{'stage':stage,'state':state,'detail':data})
    def snapshot(self):
        with self.db() as db:
            return {table:[dict(r) for r in db.execute('SELECT * FROM '+table+(' ORDER BY seq' if table=='events' else ''))] for table in ('cases','transactions','profiles','approvals','receipts','entries','escalations','events')}
    def verify_audit(self):
        prev='0'*64
        with self.db() as db:
            for r in db.execute('SELECT * FROM events ORDER BY seq'):
                body=canonical({'case_id':r['case_id'],'payload':json.loads(r['payload']),'created':r['created']})
                if r['prev_hash']!=prev or hashlib.sha256((prev+body).encode()).hexdigest()!=r['hash']: return False
                prev=r['hash']
        return True
