"""EraMemory E01 portable local reference, format 1.

Only operate on an authorized closed local file. The caller must prove scope,
access, and write permission before any read. These functions create a NEW
candidate; they never publish or replace a provider's permanent source.
"""
import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

APP_ID=0x45524D31
SCHEMA="EraMemory.Storage/1"
KINDS={"Personal","Project","Digital Legacy","Group"}
FIELDS=("passport","L0","L1","L2","links","L3")
def require(ok,msg):
    if not ok: raise ValueError(msg)
def json_bytes(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
def digest(x):
    return hashlib.sha256(json_bytes(x)).hexdigest()
def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def key(x):
    return isinstance(x,str) and bool(x.strip())
def unique(items,field):
    require(isinstance(items,list),"expected list")
    require(all(isinstance(r,dict) and key(r.get(field)) for r in items),"missing identity")
    keys=[r[field] for r in items]
    require(len(set(keys))==len(keys),"duplicate identity")
    return set(keys)
def validate(b):
    require(isinstance(b,dict) and set(b)==set(FIELDS),"unknown or incomplete bundle")
    p=b["passport"]
    require(isinstance(p,dict) and p.get("schema")==SCHEMA and key(p.get("scopeKey")) and p.get("kind") in KINDS,"binding")
    v=p.get("knowledgeVersion")
    require(type(v) is int and v>=1 and p.get("predecessor")== (v-1 if v>1 else None),"version")
    require(isinstance(b["L0"],dict) and isinstance(b["L1"],dict),"map")
    ids=unique(b["L2"],"id")
    for r in b["L2"]:
        require("content" in r and r.get("applicability") in {"current","superseded","needs_review"}
                and type(r.get("archived")) is bool and type(r.get("useRestricted")) is bool,"record state")
    unique(b["links"],"id")
    for r in b["links"]:
        require(r.get("source") in ids and r.get("target") in ids and key(r.get("kind")),"link")
    unique(b["L3"],"eventId")
    require(len(b["L3"])>0,"initial history required")
    versions=[]
    for e in b["L3"]:
        require(key(e.get("operationId")) and type(e.get("version")) is int
                and 1<=e["version"]<=v and key(e.get("action")),"history")
        versions.append(e["version"])
    require(versions==sorted(versions) and set(versions)==set(range(1,v+1)),"history versions")
    json_bytes(b)
    return b
def init(scope,kind,op):
    require(key(op),"operation")
    return validate(dict(passport=dict(schema=SCHEMA,scopeKey=scope,kind=kind,knowledgeVersion=1,predecessor=None),
        L0={},L1={},L2=[],links=[],L3=[dict(eventId=op+"-1",operationId=op,version=1,action="initialize")]))
def read_sqlite(path):
    uri=Path(path).resolve().as_uri()+"?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri,uri=True)) as c:
        c.execute("PRAGMA query_only=ON"); c.execute("PRAGMA trusted_schema=OFF")
        require(c.execute("PRAGMA application_id").fetchone()[0]==APP_ID and c.execute("PRAGMA user_version").fetchone()[0]==1,"not portable storage/1")
        require(c.execute("PRAGMA integrity_check").fetchall()==[("ok",)],"integrity")
        require(not c.execute("PRAGMA foreign_key_check").fetchall(),"foreign keys")
        schema=c.execute("select name,type from sqlite_master where name not like 'sqlite_%'").fetchall()
        require(set(schema)=={(x,"table") for x in ("sections","knowledge","links","history")}|{("knowledge_state","index"),("history_operation","index")},"unexpected database schema")
        b={k:json.loads(s) for k,s in c.execute("select name,body from sections")}
        k=c.execute("select id,applicability,archived,use_restricted,body from knowledge order by pos").fetchall()
        b["L2"]=[json.loads(r[4]) for r in k]
        require(all((r[0],r[1],r[2],r[3])==(x["id"],x["applicability"],int(x["archived"]),int(x["useRestricted"])) for r,x in zip(k,b["L2"])),"record index mismatch")
        l=c.execute("select id,source,target,kind,body from links order by pos").fetchall()
        b["links"]=[json.loads(r[4]) for r in l]
        require(all(tuple(r[:4])==(x["id"],x["source"],x["target"],x["kind"]) for r,x in zip(l,b["links"])),"link index mismatch")
        h=c.execute("select event_id,operation_id,version,body from history order by pos").fetchall()
        b["L3"]=[json.loads(r[3]) for r in h]
        require(all(tuple(r[:3])==(x["eventId"],x["operationId"],x["version"]) for r,x in zip(h,b["L3"])),"event index mismatch")
        return validate(b)
def write_sqlite(path,b):
    with open(path,"xb"): pass
    try:
        with closing(sqlite3.connect(Path(path))) as c,c:
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA journal_mode=DELETE")
            c.execute("PRAGMA synchronous=FULL")
            c.execute("PRAGMA application_id=%d"%APP_ID)
            c.execute("PRAGMA user_version=1")
            c.executescript("""
                CREATE TABLE sections(name TEXT PRIMARY KEY,body TEXT NOT NULL);
                CREATE TABLE knowledge(id TEXT PRIMARY KEY,pos INTEGER UNIQUE NOT NULL,
                    applicability TEXT NOT NULL,archived INTEGER NOT NULL,use_restricted INTEGER NOT NULL,body TEXT NOT NULL);
                CREATE INDEX knowledge_state ON knowledge(applicability,archived,use_restricted);
                CREATE TABLE links(id TEXT PRIMARY KEY,pos INTEGER UNIQUE NOT NULL,
                    source TEXT NOT NULL REFERENCES knowledge(id),target TEXT NOT NULL REFERENCES knowledge(id),kind TEXT NOT NULL,body TEXT NOT NULL);
                CREATE TABLE history(event_id TEXT PRIMARY KEY,pos INTEGER UNIQUE NOT NULL,operation_id TEXT NOT NULL,
                    version INTEGER NOT NULL,body TEXT NOT NULL);
                CREATE INDEX history_operation ON history(operation_id);
            """)
            body=lambda x:json_bytes(x).decode()
            c.executemany("insert into sections values(?,?)",[(k,body(b[k])) for k in ("passport","L0","L1")])
            c.executemany("insert into knowledge values(?,?,?,?,?,?)",[(r["id"],i,r["applicability"],int(r["archived"]),int(r["useRestricted"]),body(r)) for i,r in enumerate(b["L2"])])
            c.executemany("insert into links values(?,?,?,?,?,?)",[(r["id"],i,r["source"],r["target"],r["kind"],body(r)) for i,r in enumerate(b["links"])])
            c.executemany("insert into history values(?,?,?,?,?)",[(r["eventId"],i,r["operationId"],r["version"],body(r)) for i,r in enumerate(b["L3"])])
        require(read_sqlite(path)==b,"readback mismatch")
    except BaseException:
        Path(path).unlink(missing_ok=True)
        raise
def text_markdown(b):
    return "# EraMemory Storage/1\n\n"+"\n".join("## "+k+"\n\n```json\n"+json.dumps(b[k],ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n```\n" for k in FIELDS)
def read_markdown(path):
    text=Path(path).read_text(encoding="utf-8")
    pattern="# EraMemory Storage/1\n\n"+"\n".join("## "+k+"\n\n```json\n(.*?)\n```\n" for k in FIELDS)
    m=re.fullmatch(pattern,text,re.S)
    require(m is not None,"unknown Markdown layout")
    def pairs(xs):
        d={}
        for k,v in xs:
            require(k not in d,"duplicate JSON key");d[k]=v
        return d
    return validate(dict(zip(FIELDS,[json.loads(t,object_pairs_hook=pairs) for t in m.groups()])))
def read(path):
    with open(path,"rb") as f: sig=f.read(16)
    return read_sqlite(path) if sig==b"SQLite format 3\0" else read_markdown(path)
def write(path,fmt,b):
    validate(b)
    if fmt=="sqlite":write_sqlite(path,b)
    elif fmt=="md":
        with open(path,"x",encoding="utf-8",newline="\n") as f:f.write(text_markdown(b))
        try:require(read_markdown(path)==b,"readback mismatch")
        except BaseException:
            Path(path).unlink(missing_ok=True);raise
    else:raise ValueError("unknown output format")
def candidate(source,destination,fmt,expected,new,op):
    require(file_sha(source)==expected,"stale source bytes")
    old=read(source);validate(new)
    p,q=old["passport"],new["passport"]
    require(all(p[k]==q[k] for k in ("schema","scopeKey","kind")),"scope mismatch")
    history=old["L3"]
    if any(e["operationId"]==op for e in history):
        require(old==new,"operation conflict")
        return "ALREADY_APPLIED"
    require(q["knowledgeVersion"]==p["knowledgeVersion"]+1 and q["predecessor"]==p["knowledgeVersion"],"stale logical version")
    require(new["L3"][:len(history)]==history and len(new["L3"])>len(history),"history altered")
    require(all(e["operationId"]==op and e["version"]==q["knowledgeVersion"] for e in new["L3"][len(history):]),"operation mismatch")
    previous={r["id"]:r for r in old["L2"]}; current={r["id"]:r for r in new["L2"]}
    require(set(previous)<=set(current),"ordinary deletion blocked")
    require(all(not previous[k]["useRestricted"] or current[k]["useRestricted"] for k in previous),"ordinary removal of restriction blocked")
    require({r["id"] for r in old["links"]}<={r["id"] for r in new["links"]},"ordinary link deletion blocked")
    require((old["L2"],old["links"],old["L0"],old["L1"])!=(new["L2"],new["links"],new["L0"],new["L1"]),"no change")
    require(file_sha(source)==expected,"source changed")
    write(destination,fmt,new)
    return "PREPARED"
def report(path):
    b=read(path)
    return dict(scopeKey=b["passport"]["scopeKey"],kind=b["passport"]["kind"],version=b["passport"]["knowledgeVersion"],
                records=len(b["L2"]),events=len(b["L3"]),content_sha256=digest(b),file_sha256=file_sha(path))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    n=sub.add_parser("init");n.add_argument("destination");n.add_argument("format",choices=["sqlite","md"]);n.add_argument("scope");n.add_argument("kind",choices=sorted(KINDS));n.add_argument("operation")
    n=sub.add_parser("verify");n.add_argument("source")
    n=sub.add_parser("convert");n.add_argument("source");n.add_argument("destination");n.add_argument("format",choices=["sqlite","md"]);n.add_argument("expected_sha")
    n=sub.add_parser("candidate");n.add_argument("source");n.add_argument("destination");n.add_argument("format",choices=["sqlite","md"]);n.add_argument("expected_sha");n.add_argument("bundle");n.add_argument("operation")
    a=parser.parse_args()
    if a.cmd=="verify": print(json.dumps(report(a.source),ensure_ascii=False));return
    if a.cmd=="init": write(a.destination,a.format,init(a.scope,a.kind,a.operation))
    if a.cmd=="convert":
        require(file_sha(a.source)==a.expected_sha,"stale source")
        b=read(a.source);require(file_sha(a.source)==a.expected_sha,"source changed");write(a.destination,a.format,b)
    if a.cmd=="candidate":
        status=candidate(a.source,a.destination,a.format,a.expected_sha,json.loads(Path(a.bundle).read_text(encoding="utf-8")),a.operation)
        if status=="ALREADY_APPLIED":print(json.dumps({"status":status}));return
    print(json.dumps(dict(status="PREPARED",**report(a.destination)),ensure_ascii=False))
if __name__=="__main__":main()
