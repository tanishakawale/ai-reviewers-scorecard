"""Aggregate finalized real reviews without mixing models, versions, contexts or provenance."""
from collections import defaultdict
from statistics import mean, median
from .engine import metrics

def mean_defined(values):
    clean=[v for v in values if v is not None]
    return mean(clean) if clean else None

def aggregate(results):
    grouped=defaultdict(list)
    for row in results:
        if row["source"]!="simulated_fixture":
            grouped[(row["reviewer"],row["model"],row["model_version"],row["condition"],row["source"])].append(row)
    output=[]
    for (reviewer,model,version,condition,source),rows in grouped.items():
        final=[r for r in rows if r["finalized"]]
        counts={k:sum(r[k] for r in final) for k in ("tp","fp","fn")}
        categories={}
        for category in sorted({r["category"] for r in final if r["kind"]=="defect"}):
            subset=[r for r in final if r["category"]==category and r["kind"]=="defect"]
            tally={k:sum(r[k] for r in subset) for k in ("tp","fp","fn")}
            categories[category]={"runs":len(subset),**tally,**metrics(**tally),"detection_rate":tally["tp"]/len(subset)}
        clean=[r for r in final if r["kind"]=="control"]
        latencies=sorted(r["latency_ms"] for r in final if r["latency_ms"] is not None)
        p95=latencies[max(0,__import__("math").ceil(.95*len(latencies))-1)] if latencies else None
        output.append({"reviewer":reviewer,"model":model,"model_version":version,"condition":condition,"source":source,
            "observed_runs":len(rows),"finalized_runs":len(final),"pending_runs":len(rows)-len(final),
            "unique_cases":len({r["benchmark_id"] for r in final}),"micro":{**counts,**metrics(**counts)} if final else None,
            "macro_by_defect_category":{k:mean_defined([v[k] for v in categories.values()]) for k in ("precision","recall","f1")},
            "categories":categories,"clean_runs":len(clean),
            "clean_false_alarm_rate":sum(r["fp"]>0 for r in clean)/len(clean) if clean else None,
            "clean_any_finding_rate":sum(r["finding_count"]>0 for r in clean)/len(clean) if clean else None,
            "average_latency_ms":mean(latencies) if latencies else None,"median_latency_ms":median(latencies) if latencies else None,
            "p95_latency_ms":p95,"total_observed_tokens":sum(r["total_tokens"] for r in final if r["total_tokens"] is not None),
            "cost_known_runs":sum(r["cost_usd"] is not None for r in final),
            "total_known_cost_usd":sum(r["cost_usd"] for r in final if r["cost_usd"] is not None) if any(r["cost_usd"] is not None for r in final) else None})
    return output
