"""Read-only local dashboard over real experiment reports and optional private inspection."""
import json
import os
from pathlib import Path
import re
import sqlite3
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from backend.scorecard.benchmarking.pilot import mutate, read_commit

ROOT=Path(__file__).resolve().parents[3]
router=APIRouter(prefix="/dashboard",tags=["dashboard"])

def checked_file(path, directory):
    # Refuse report/receipt symlinks escaping the intended repository directory.
    root=ROOT.resolve()/directory
    if not path.is_file() or not path.resolve().is_relative_to(root):
        raise HTTPException(404,"File not found")
    return path

def report_path(name,extension="json"):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",name) or extension not in ("json","csv"):
        raise HTTPException(404,"Report not found")
    path=ROOT/"reports"/f"{name}-comparison.{extension}"
    return checked_file(path,"reports")

def load(path):
    directory=".private" if path.is_relative_to(ROOT/".private") else "reports"
    return json.loads(checked_file(path,directory).read_text(encoding="utf-8"))

def private_access(request):
    if os.getenv("SCORECARD_PRIVATE_DASHBOARD")!="1" or not request.client or request.client.host not in ("127.0.0.1","::1","testclient"):
        raise HTTPException(403,"Private inspection is disabled outside the explicit local mode")
    origin=request.headers.get("origin")
    allowed={f"http://{host}:{port}" for host in ("localhost","127.0.0.1") for port in (5174,8001)}
    if (origin is not None and origin not in allowed) or request.headers.get("sec-fetch-site")=="cross-site":
        raise HTTPException(403,"Cross-origin private inspection denied")

@router.get("/experiments")
def experiments():
    results=[]
    for path in sorted((ROOT/"reports").glob("*-comparison.json")):
        data=load(path)
        if "experiment" in data and "conditions" in data:
            results.append(data)
    return {"experiments":results,"private_inspection_enabled":os.getenv("SCORECARD_PRIVATE_DASHBOARD")=="1"}

@router.get("/context-study")
def context_study():
    path=ROOT/"reports"/"context-study.json"
    return {"study":load(path) if path.is_file() else None}

@router.get("/context-study/download/{extension}")
def download_context_study(extension:str):
    if extension not in ("csv","json"):raise HTTPException(404,"Report not found")
    path=ROOT/"reports"/f"context-study.{extension}"
    if not path.is_file():raise HTTPException(404,"Report not found")
    return FileResponse(checked_file(path,"reports"),filename=path.name,media_type="application/json" if extension=="json" else "text/csv")

@router.get("/leaderboard")
def leaderboard():
    path=ROOT/"reports"/"leaderboard.json"
    if not path.is_file(): return {"leaderboard":None}
    return {"leaderboard":load(path)}

@router.get("/leaderboard/download/{extension}")
def download_leaderboard(extension:str):
    if extension not in ("csv","json"):raise HTTPException(404,"Report not found")
    path=ROOT/"reports"/f"leaderboard.{extension}"
    if not path.is_file():raise HTTPException(404,"Report not found")
    return FileResponse(checked_file(path,"reports"),filename=path.name,media_type="application/json" if extension=="json" else "text/csv")

@router.get("/experiments/{name}")
def experiment(name:str):
    return load(report_path(name))

@router.get("/download/{name}/{extension}")
def download(name:str,extension:str):
    path=report_path(name,extension)
    return FileResponse(checked_file(path,"reports"),filename=path.name,media_type="application/json" if extension=="json" else "text/csv")

@router.get("/experiments/{name}/runs")
def runs(name:str,request:Request):
    private_access(request)
    report_path(name)
    db_path=ROOT/".private"/"orchestration"/"runs.sqlite3"
    if not db_path.is_file():return {"runs":[]}
    uri=checked_file(db_path,".private").resolve().as_uri()+"?mode=ro"
    with sqlite3.connect(uri,uri=True) as db:
        db.row_factory=sqlite3.Row
        records=db.execute("SELECT j.spec,j.result_id,j.state FROM experiment_jobs e JOIN jobs j ON j.job_key=e.job_key WHERE e.name=? ORDER BY e.ordinal",(name,)).fetchall()
    output=[]
    for record in records:
        spec=json.loads(record["spec"])
        run_id=record["result_id"]
        score={}
        if run_id and re.fullmatch(r"[0-9a-f]{32}",run_id):
            path=ROOT/".private"/"evaluations"/(run_id+".json")
            if path.is_file():score=load(path)
        output.append({"run_id":run_id,"benchmark_id":spec["benchmark_id"],"condition":spec["condition"],"repetition":spec["repetition"],
                       "state":record["state"],"finalized":score.get("finalized"),"tp":score.get("tp"),"fp":score.get("fp"),
                       "fn":score.get("fn"),"finding_count":score.get("finding_count"),"category":score.get("category"),
                       "latency_ms":score.get("latency_ms")})
    return {"runs":output}

@router.get("/runs/{run_id}")
def run_detail(run_id:str,request:Request):
    private_access(request)
    if not re.fullmatch(r"[0-9a-f]{32}",run_id):raise HTTPException(404,"Run not found")
    path=ROOT/".private"/"evaluations"/(run_id+".json")
    if not path.is_file():raise HTTPException(404,"Run not found")
    score=load(path)
    case=None
    for batch in ("pilot","batch2","batch3"):
        manifest=ROOT/".private"/"dataset"/(batch+".json")
        if manifest.is_file():
            case=next((c for c in load(manifest) if c["id"]==score["benchmark_id"]),None)
            if case:break
    if not case:return {"evaluation":score,"ground_truth":None,"diff":None}
    source=read_commit(score["baseline_commit"],case["file"])
    _,diff=mutate({case["file"]:source},case)
    return {"evaluation":score,"ground_truth":{"title":case["title"],"category":case["category"],
        "description":case["description"],"severity":case["severity"],"expected":case["expected"],"file":case["file"]},
        "diff":diff}
