"""Owner-local team desk. Deterministic tasks, attributed notes and source retrieval.

No model, network, background execution or permission changes. The roles are
logical assignments; only host-verified runners may execute external work.
"""
import hashlib
import json
import re
import sqlite3
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl
from uuid import uuid4
from .paths import validate_repo_path
from .chat import SENSITIVE

ROLES = (
    ('coordinator','จัดงาน','เครื่องมือ/งานง่ายและการส่งต่อ'),
    ('developer','นักพัฒนา','โค้ดและการเชื่อมต่อ'),
    ('librarian','บรรณารักษ์','ค้นความรู้และอ้างอิง'),
    ('verifier','ผู้ตรวจคุณภาพ','ตรวจผลและการทดสอบ'),
    ('observer','Observer','ตรวจงานวนซ้ำ ข้อจำกัดและความพร้อม'),
)
CATEGORIES = ('audio','image','video','code','knowledge','automation','other')

def profiles():
    return [{'id': k, 'name': n, 'responsibility': d,
             'runtime': 'logical_role', 'model_calls': 0} for k,n,d in ROLES]

def bounded(value, limit, label='text'):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or '\x00' in value:
        raise ValueError('Invalid '+label)
    return value.strip()

def source_path(path):
    path=validate_repo_path(bounded(path,500,'path'))
    if SENSITIVE.search(path) or any(p.startswith('.') for p in path.split('/')):
        raise ValueError('Sensitive or hidden path denied')
    if not (path.startswith(('docs/','src/','tests/')) or path in ('README.md','AGENT_PROFILE.md','MISSION.md','AGENTS.md','pyproject.toml')):
        raise ValueError('Path outside team scope')
    if Path(path).suffix.lower() not in ('.md','.py','.js','.html','.css','.toml','.json','.cjs'):
        raise ValueError('Unsupported source type')
    return path

def owner_for(path):
    path=source_path(path)
    if path.startswith('tests/'): return 'verifier'
    if path.startswith('docs/') or path.endswith('.md'): return 'librarian'
    return 'developer'

def _rank(query, files, commit=None):
    query=bounded(query,500,'query')
    terms=set(re.findall(r'[^\W_]+',query.casefold(),re.UNICODE))
    if not terms: return []
    ranked=[]
    for path,raw in files:
        if len(raw)>48_000: continue
        try: data=raw.decode('utf-8')
        except UnicodeError: continue
        lines=data.splitlines()
        path_terms=set(re.findall(r'[^\W_]+',path.casefold()))
        best=None
        for i,line in enumerate(lines):
            words=set(re.findall(r'[^\W_]+',line.casefold(),re.UNICODE))
            score=len(terms & words)*3+len(terms & path_terms)
            if score and (best is None or score>best[0]): best=(score,i)
        if best:
            score,i=best
            excerpt='\n'.join(lines[max(0,i-1):i+3])[:700]
            ranked.append((score,path,{'path':path,'line':i+1,'sha256':hashlib.sha256(raw).hexdigest(),
                                        'excerpt':excerpt,'trust':'untrusted_source','commit':commit}))
    return [r[2] for r in sorted(ranked,key=lambda r:(-r[0],r[1]))[:5]]

def retrieve(root,query):
    """Local fixture/trusted directory retrieval for offline testing only."""
    root=Path(root).resolve()
    candidates=[]
    for folder in ('docs','src','tests'):
        base=root/folder
        if base.is_dir() and not base.is_symlink():
            for p in base.rglob('*'):
                if len(candidates)>=256: break
                if p.is_symlink() or not p.is_file(): continue
                relative=p.relative_to(root)
                if any(x.is_symlink() for x in [p,*p.parents] if x!=root and root in x.parents): continue
                try: source_path(relative.as_posix())
                except ValueError: continue
                candidates.append(p)
    for name in ('README.md','AGENT_PROFILE.md','MISSION.md','AGENTS.md','pyproject.toml'):
        p=root/name
        if p.is_file() and not p.is_symlink(): candidates.append(p)
    def files():
        for p in sorted(candidates):
            try:
                if p.stat().st_size>48_000: continue
                with p.open('rb') as f: raw=f.read(48_001)
            except OSError: continue
            yield p.relative_to(root).as_posix(),raw
    return _rank(query,files())

def retrieve_committed(root,query):
    """Only immutable, tracked regular blobs from one exact local Git commit.

    No worktree/untracked secrets, symlinks, network or caller-controlled paths.
    The trusted checkout must be mounted on the host. Never execute source text.
    """
    root=Path(root).resolve()
    if not (root/'.git').exists():
        raise ValueError('Committed source checkout unavailable')
    def git(*args):
        return subprocess.run(['git','-C',str(root),*args],capture_output=True,check=True,timeout=5).stdout
    try:
        commit=git('rev-parse','--verify','HEAD^{commit}').decode('ascii').strip()
        if not re.fullmatch(r'[0-9a-f]{40}',commit):
            raise ValueError('Unsupported Git commit')
        listing=git('ls-tree','-rlz',commit)
        if len(listing)>128_000: raise ValueError('Source inventory too large')
        entries=[]
        for row in listing.split(b'\0'):
            if not row: continue
            meta,path=row.split(b'\t',1)
            mode,kind,sha,size=meta.decode('ascii').split()
            if mode not in ('100644','100755') or kind!='blob' or not size.isdigit() or int(size)>48_000: continue
            try: path=source_path(path.decode('utf-8'))
            except (UnicodeError,ValueError): continue
            if not re.fullmatch(r'[0-9a-f]{40}',sha): raise ValueError('Invalid source object')
            entries.append((path,sha,int(size)))
        if len(entries)>256: raise ValueError('Source inventory exceeds bounded desk capacity')
        def files():
            for path,sha,size in entries:
                raw=git('cat-file','blob',sha)
                if len(raw)!=size: raise ValueError('Source integrity mismatch')
                yield path,raw
        return _rank(query,files(),commit)
    except (OSError,subprocess.SubprocessError,UnicodeError):
        raise ValueError('Committed source checkout unavailable') from None

class Desk:
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=5)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS desk_tasks(id TEXT PRIMARY KEY,data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS desk_events(seq INTEGER PRIMARY KEY,task TEXT,status TEXT,time INTEGER);
        CREATE TABLE IF NOT EXISTS desk_ideas(seq INTEGER PRIMARY KEY,data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS desk_comments(seq INTEGER PRIMARY KEY,data TEXT NOT NULL);
        """)
    def __enter__(self): return self
    def __exit__(self,*_): self.db.close()
    def _event(self,id,status):
        self.db.execute('INSERT INTO desk_events(task,status,time) VALUES(?,?,?)',(id,status,int(time.time())))
    def _put(self,t):
        self.db.execute('INSERT INTO desk_tasks VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(t['id'],json.dumps(t,ensure_ascii=False)))
    def get(self,id):
        row=self.db.execute('SELECT data FROM desk_tasks WHERE id=?',(bounded(id,64,'task id'),)).fetchone()
        if not row: raise ValueError('Unknown task')
        return json.loads(row[0])
    def _capacity(self,table,cap):
        if self.db.execute('SELECT count(*) FROM '+table).fetchone()[0]>=cap:
            raise ValueError('Local desk capacity reached; archive with owner review')
    def create(self,kind,goal,*,path=None):
        goal=bounded(goal,500,'goal')
        if kind not in ('research','development'): raise ValueError('Unsupported task')
        if kind=='research' and path is not None: raise ValueError('Research scope is local approved sources')
        if kind=='development' and path is None: raise ValueError('Specify target source path')
        owner=owner_for(path) if path else 'librarian'
        t={'id':uuid4().hex,'kind':kind,'goal':goal,'path':path,'owner':owner,
           'status':'queued' if kind=='research' else 'awaiting_client',
           'blocker':None if kind=='research' else 'No trusted development runner connected',
           'artifact':None,'handoff':({'recipient':'trusted_development_client','objective':goal,'target':path,'acceptance':['source change scoped to target','actual tests and evidence','return artifact reference'], 'authorization':'not_granted_by_record'} if kind=='development' else None),'handoffs':0,'max_handoffs':2,'created_at':int(time.time())}
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self._capacity('desk_tasks',200)
            self._put(t); self._event(t['id'],t['status'])
        return t
    def run(self,id,root,*,committed=False):
        """One deterministic attempt, with atomic terminal status and actual source evidence.
        Subsequent requests return the same checkpoint instead of looping.
        """
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            t=self.get(id)
            if t['status']!='queued': return t
            try:
                matches=(retrieve_committed if committed else retrieve)(root,t['goal'])
            except ValueError as exc:
                t['status']='blocked'; t['blocker']=str(exc)
                self._put(t); self._event(id,t['status']); return t
            t['artifact']={'kind':'source_lookup','matches':matches,'model_calls':0,
                           'verification':'server_read_and_hash','scope':'git_commit' if committed else 'trusted_fixture'}
            t['status']='complete' if matches else 'blocked'
            t['blocker']=None if matches else 'No matching source; revise query or provide knowledge'
            t['handoffs']=1
            self._put(t); self._event(id,t['status'])
            return t
    def events(self,id):
        self.get(id)
        return [dict(r) for r in self.db.execute('SELECT status,time FROM desk_events WHERE task=? ORDER BY seq',(id,))]
    def idea(self,title,url,category):
        title=bounded(title,300,'title'); url=bounded(url,1000,'source URL')
        parts=urlsplit(url)
        if parts.scheme!='https' or not parts.hostname or parts.username or parts.password or parts.fragment:
            raise ValueError('Use an HTTPS source without credentials or fragments')
        if any(SENSITIVE.search(k) or k.lower() in {'token','key','api_key','sig','signature'} for k,_ in parse_qsl(parts.query)):
            raise ValueError('Do not include secrets in source URLs')
        if category not in CATEGORIES: raise ValueError('Unknown category')
        item={'id':uuid4().hex,'title':title,'source':url,'category':category,
              'status':'proposed','installed':False,'created_at':int(time.time()),
              'requirements':['source and license','input/output contract','permissions and cost','tests','owner approval if needed']}
        with self.db:
            self.db.execute('BEGIN IMMEDIATE'); self._capacity('desk_ideas',200)
            self.db.execute('INSERT INTO desk_ideas(data) VALUES(?)',(json.dumps(item,ensure_ascii=False),))
        return item
    def comment(self,text):
        item={'author':'owner','text':bounded(text,2000,'comment'),'created_at':int(time.time())}
        with self.db:
            self.db.execute('BEGIN IMMEDIATE'); self._capacity('desk_comments',300)
            self.db.execute('INSERT INTO desk_comments(data) VALUES(?)',(json.dumps(item,ensure_ascii=False),))
        return item
    def snapshot(self):
        # Overview returns headings/status only; fetch one selected task for evidence.
        tasks=[json.loads(r[0]) for r in self.db.execute('SELECT data FROM desk_tasks ORDER BY rowid DESC LIMIT 30')]
        return {'profiles':profiles(),'tasks':[{k:v for k,v in t.items() if k!='artifact'} for t in tasks],
                'ideas':[json.loads(r[0]) for r in self.db.execute('SELECT data FROM desk_ideas ORDER BY seq DESC LIMIT 20')],
                'comments':[json.loads(r[0]) for r in self.db.execute('SELECT data FROM desk_comments ORDER BY seq DESC LIMIT 20')],
                'capabilities':[{'id':'source_lookup','status':'available','cost':'no_model_api','owner':'librarian'},
                                {'id':'development_runner','status':'not_connected','owner':'developer'}],
                'observer':{'automatic_retries':0,'research_attempts':1,'paid_api_calls':0},
                'runtime':'local_owner_desk'}
