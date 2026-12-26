"""Deterministic, conservative matching and auditable strict metrics."""
from __future__ import annotations
from collections import Counter
from difflib import SequenceMatcher
import re

def changed_lines(old: str,new: str) -> list[tuple[int,int]]:
    spans=[]
    for tag,_i,_j,a,b in SequenceMatcher(None,old.splitlines(),new.splitlines(),autojunk=False).get_opcodes():
        if tag!="equal":
            # A deletion has a zero-width anchor at the neighboring proposed line.
            spans.append((a+1,max(a+1,b)))
    return spans

def normalize_path(value):
    value=value.replace("\\","/").removeprefix("./")
    if value.startswith(("a/","b/")): value=value[2:]
    return value

def strong_match(finding,case,spans,groups,tolerance=5):
    if case["kind"]!="defect" or not groups:
        return False,"No injected defect or no semantic rubric"
    if normalize_path(finding.file)!=case["file"]:
        return False,"Reported file differs from annotated file"
    if not any(lo-tolerance<=finding.line<=hi+tolerance for lo,hi in spans):
        return False,"Reported line is outside the mutation neighborhood"
    # Require mechanism + impact evidence in the explanation itself, not just a suggested fix.
    text=finding.description
    missing=[group for group in groups if not any(re.search(p,text,re.I) for p in group)]
    if missing:
        return False,"Location matches but semantic evidence is incomplete"
    return True,"Annotated file, mutation neighborhood and all case-specific semantic groups match"

def metrics(tp,fp,fn):
    return {
        "precision":tp/(tp+fp) if tp+fp else None,
        "recall":tp/(tp+fn) if tp+fn else None,
        "f1":2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
    }

def evaluate(result,case,spans,groups,manual=None):
    manual=manual or {}
    rows=[]
    matched=False
    counter=Counter()
    for i,finding in enumerate(result.findings):
        override=manual.get(str(i))
        if override:
            decision=override["decision"]
            reason=override["reason"]
            method="human"
            if decision=="match" and case["kind"]!="defect":
                raise ValueError("A clean control has no injected defect to match")
        else:
            yes,reason=strong_match(finding,case,spans,groups)
            decision="match" if yes else "pending"
            method="deterministic"
        if decision=="match":
            if matched:
                decision="duplicate"
                reason+="; same sole injected defect already credited"
            else:
                matched=True
        if decision not in {"match","duplicate","pending","false_positive","partial","valid_unannotated"}:
            raise ValueError("Invalid adjudication")
        counter[decision]+=1
        rows.append({"finding_index":i,"decision":decision,"method":method,"reason":reason,
                     "finding":finding.model_dump()})
    # Marking a finding duplicate without a credited match is unresolved.
    if counter["duplicate"] and not matched:
        for row in rows:
            if row["decision"]=="duplicate":
                row["decision"]="pending"
                row["reason"]="Duplicate cannot be resolved without a matching primary finding"
        counter["pending"]+=counter["duplicate"];counter["duplicate"]=0
    tp=int(matched)
    fp=counter["false_positive"]+counter["partial"]
    fn=int(case["kind"]=="defect" and not matched)
    final=counter["pending"]==0
    return {"run_id":result.run_id,"benchmark_id":result.benchmark_id,"baseline_commit":result.baseline_commit,
            "reviewer":result.reviewer,"model":result.model,"model_version":result.model_version,
            "condition":result.condition,"source":result.source,"category":case["category"],"kind":case["kind"],
            "finalized":final,"tp":tp if final else None,"fp":fp if final else None,"fn":fn if final else None,
            "metrics":metrics(tp,fp,fn) if final else None,
            "pending":counter["pending"],"duplicates":counter["duplicate"],"partial":counter["partial"],
            "valid_unannotated":counter["valid_unannotated"],"finding_count":len(rows),
            "latency_ms":result.latency_ms,"total_tokens":result.total_tokens,"cost_usd":result.cost_usd,
            "decisions":rows}
