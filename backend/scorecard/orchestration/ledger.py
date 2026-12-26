"""Durable local request ledger; one SQLite writer at a time, isolated from benchmark DB."""
from contextlib import contextmanager
from hashlib import sha256
import json
import sqlite3
import time
from uuid import uuid4

SCHEMA="""
CREATE TABLE IF NOT EXISTS experiments(
 name TEXT PRIMARY KEY, config TEXT NOT NULL, max_calls INTEGER NOT NULL CHECK(max_calls>0),
 spent_calls INTEGER NOT NULL DEFAULT 0 CHECK(spent_calls>=0 AND spent_calls<=max_calls)
);
CREATE TABLE IF NOT EXISTS jobs(
 job_key TEXT PRIMARY KEY, spec TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
 result_id TEXT UNIQUE, model_version TEXT, error TEXT, next_eligible REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS experiment_jobs(
 name TEXT NOT NULL REFERENCES experiments(name), job_key TEXT NOT NULL REFERENCES jobs(job_key),
 ordinal INTEGER NOT NULL, PRIMARY KEY(name,job_key), UNIQUE(name,ordinal)
);
CREATE TABLE IF NOT EXISTS attempts(
 id TEXT PRIMARY KEY, job_key TEXT NOT NULL REFERENCES jobs(job_key), name TEXT NOT NULL REFERENCES experiments(name),
 started REAL NOT NULL, finished REAL, state TEXT NOT NULL, error TEXT
);
"""

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"))

def job_id(spec):
    return sha256(canonical(spec).encode()).hexdigest()

class Ledger:
    def __init__(self,path):
        self.conn=sqlite3.connect(path,timeout=10,isolation_level=None)
        self.conn.row_factory=sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
    def close(self): self.conn.close()
    @contextmanager
    def tx(self):
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
    def plan(self,name,config,specs,max_calls):
        with self.tx():
            current=self.conn.execute("SELECT config,max_calls FROM experiments WHERE name=?",(name,)).fetchone()
            if current:
                if current["config"]!=canonical(config) or current["max_calls"]!=max_calls:
                    raise ValueError("Existing experiment has a different immutable plan or budget")
                return
            self.conn.execute("INSERT INTO experiments(name,config,max_calls) VALUES (?,?,?)",(name,canonical(config),max_calls))
            for i,spec in enumerate(specs):
                k=job_id(spec)
                self.conn.execute("INSERT OR IGNORE INTO jobs(job_key,spec) VALUES (?,?)",(k,canonical(spec)))
                self.conn.execute("INSERT INTO experiment_jobs VALUES (?,?,?)",(name,k,i))
    def experiment(self,name):
        row=self.conn.execute("SELECT * FROM experiments WHERE name=?",(name,)).fetchone()
        if not row: raise ValueError("Experiment does not exist")
        return dict(row)
    def jobs(self,name):
        return [dict(r) for r in self.conn.execute(
            "SELECT j.* FROM experiment_jobs e JOIN jobs j ON j.job_key=e.job_key WHERE e.name=? ORDER BY e.ordinal",(name,))]
    def adopt(self,k,result_id,model_version):
        with self.tx():
            if self.conn.execute("SELECT 1 FROM jobs WHERE result_id=?",(result_id,)).fetchone():
                return False
            r=self.conn.execute("UPDATE jobs SET state='succeeded',result_id=?,model_version=?,error=NULL WHERE job_key=? AND state='pending'",
                                (result_id,model_version,k))
            return r.rowcount==1
    def claim(self,name,k):
        with self.tx():
            exp=self.conn.execute("SELECT spent_calls,max_calls FROM experiments WHERE name=?",(name,)).fetchone()
            if exp["spent_calls"]>=exp["max_calls"]: return None
            row=self.conn.execute("SELECT j.state,j.next_eligible FROM jobs j JOIN experiment_jobs e ON e.job_key=j.job_key WHERE e.name=? AND j.job_key=?",(name,k)).fetchone()
            if not row or row["state"] not in ("pending","rate_limited") or row["next_eligible"]>time.time():
                return None
            attempt=uuid4().hex
            self.conn.execute("UPDATE experiments SET spent_calls=spent_calls+1 WHERE name=?",(name,))
            self.conn.execute("UPDATE jobs SET state='running',error=NULL WHERE job_key=?",(k,))
            self.conn.execute("INSERT INTO attempts(id,job_key,name,started,state) VALUES (?,?,?,?,?)",(attempt,k,name,time.time(),"running"))
            return attempt
    def finish(self,attempt,state,result_id=None,model_version=None,error=None,retry_after=0):
        if state not in ("succeeded","rate_limited","failed","uncertain"):
            raise ValueError("Invalid result state")
        if state=="succeeded" and not result_id: raise ValueError("Missing receipt")
        with self.tx():
            row=self.conn.execute("SELECT job_key,state FROM attempts WHERE id=?",(attempt,)).fetchone()
            if not row or row["state"]!="running": raise ValueError("Attempt not active")
            self.conn.execute("UPDATE attempts SET state=?,finished=?,error=? WHERE id=?",(state,time.time(),error,attempt))
            self.conn.execute("UPDATE jobs SET state=?,result_id=?,model_version=?,error=?,next_eligible=? WHERE job_key=?",
                (state,result_id,model_version,error,time.time()+retry_after,row["job_key"]))
    def recover(self,name):
        """Explicit operator acknowledgment after an interrupted process has stopped."""
        with self.tx():
            rows=self.conn.execute("SELECT a.id,a.job_key FROM attempts a WHERE a.name=? AND a.state='running'",(name,)).fetchall()
            for row in rows:
                self.conn.execute("UPDATE attempts SET state='uncertain',finished=?,error='interrupted' WHERE id=?",(time.time(),row["id"]))
                self.conn.execute("UPDATE jobs SET state='uncertain',error='interrupted' WHERE job_key=?",(row["job_key"],))
            return len(rows)
    def extend(self,name,new_max):
        with self.tx():
            old=self.experiment(name)["max_calls"]
            if new_max<=old: raise ValueError("New budget must exceed previous budget")
            self.conn.execute("UPDATE experiments SET max_calls=? WHERE name=?",(new_max,name))
    def retry_uncertain(self,name,k):
        with self.tx():
            row=self.conn.execute("SELECT j.state FROM jobs j JOIN experiment_jobs e ON e.job_key=j.job_key WHERE e.name=? AND j.job_key=?",(name,k)).fetchone()
            if not row or row["state"] not in ("uncertain","failed"): raise ValueError("Job is not retryable")
            self.conn.execute("UPDATE jobs SET state='pending',error=NULL,next_eligible=0 WHERE job_key=?",(k,))
