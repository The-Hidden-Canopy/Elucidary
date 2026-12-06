"""Local analysis of user-supplied measurement receipts for ordinary coursework and creative workloads."""
from collections import defaultdict, Counter
from hashlib import sha256
from statistics import median
import json

MAX_BYTES=2_000_000
MAX_ROWS=10000
_FIELDS={"run","revision","operation","input_id","output_id","context","duration_ns"}
def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError("duplicate receipt field")
        result[k]=v
    return result

def analyze_receipt(raw):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES: raise ValueError("receipt too large or invalid")
    data=json.loads(raw,object_pairs_hook=_unique)
    if not isinstance(data,dict) or set(data)!={"schema","rows"} or data["schema"]!="elucidary.workload.v1":
        raise ValueError("unsupported receipt schema")
    rows=data["rows"]
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS: raise ValueError("invalid row count")
    groups=defaultdict(list)
    for i,row in enumerate(rows,1):
        if not isinstance(row,dict) or set(row)!=_FIELDS: raise ValueError("invalid measurement row")
        for field in _FIELDS-{"duration_ns"}:
            value=row[field]
            if not isinstance(value,str) or not 1<=len(value)<=160 or not value.isprintable(): raise ValueError("invalid measurement identity")
        d=row["duration_ns"]
        if type(d) is not int or not 0<=d<=10**15: raise ValueError("invalid measurement duration")
        key=tuple(row[k] for k in ("revision","operation","input_id","context"))
        groups[key].append((i,row))
    findings=[]
    for key,items in sorted(groups.items()):
        if len(items)<2: continue
        counts=Counter(row["run"] for _,row in items)
        outputs={row["output_id"] for _,row in items}
        durations=[r["duration_ns"] for _,r in items]
        disagreement=len(outputs)>1
        intra=any(n>1 for n in counts.values())
        if disagreement: kind="different_reported_outputs"
        elif intra: kind="repeated_within_run"
        else: kind="matched_repeat_across_runs"
        findings.append({"revision":key[0],"operation":key[1],"input_id":key[2],"context":key[3],
             "classification":kind,"count":len(items),"runs":len(counts),"max_per_run":max(counts.values()),
             "distinct_output_ids":len(outputs),"median_duration_ns":median(durations),
             "sum_duration_ns":sum(durations),"row_numbers":[i for i,_ in items],
             "question": "What explains differing reported outputs under matching labels?" if disagreement else
                 "Was repetition needed for a new consumer or measurement?" if intra else
                 "Is timing variability consistent across independently recorded runs?",
             "needed":"Verify input and output identities, scope, revision and intended behavior. Labels alone are not proof."})
    return {"receipt_sha256":sha256(raw).hexdigest(),"rows":len(rows),"groups":len(groups),"findings":findings,
            "limitations":["Reported durations may overlap; their sum is not elapsed wall time.",
              "Equal labels do not establish equal state or prove work can be removed.",
              "This is a diagnostic reading of supplied measurements, not independent execution or verification."]}

def format_report(report):
    lines=[f"Receipt SHA-256: {report['receipt_sha256']}",f"Measurements: {report['rows']}; distinct groups: {report['groups']}"]
    for f in report["findings"]:
        lines += ["", f"{f['operation']} | {f['revision']} | {f['context']}: {f['classification']}",
                  f"Input: {f['input_id']} | {f['count']} observations across {f['runs']} runs; max {f['max_per_run']} in a run.",
                  f"Median: {f['median_duration_ns']} ns; summed measured time: {f['sum_duration_ns']} ns.",
                  f"Evidence rows: {', '.join(map(str,f['row_numbers'][:20]))}" + (" (bounded display)" if len(f['row_numbers'])>20 else ""),
                  f"Question: {f['question']}",f"Evidence needed: {f['needed']}"]
    lines += [""]+report["limitations"]
    return "\n".join(lines)
