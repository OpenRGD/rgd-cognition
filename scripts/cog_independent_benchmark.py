#!/usr/bin/env python3
"""B.3C.1: blinded-label benchmark custody and paired local evidence evaluation."""
import argparse
import copy
import http.client
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest

from cog_local_knowledge import (
    ALIAS, BASE, SPACE, Docker, Embedder, LabError, build_index, checked_corpus,
    digest, encode, exclusive_json, find_records, fixture_profile, fixture_legacy_profile,
    load_json, projection, read_bounded, request, require,
)
from cog_hybrid_retrieval import CorpusView, CASES, normal, receipt_lock, verify_receipt
from cog_deliberative_context import CHALLENGE, invoke, MODEL, ENDPOINT, MAX_WIRE, MAX_REPLY, WALL_SECONDS
from cog_epistemic_intent import NEW, read_intent, CORE, RI, PROP, CAL, MEM, HISTORY, MAPPING
from cog_model_assisted_intent import (
    PILOT, INSTRUCTIONS, MAX_OUTPUT, PERCEPTION, STATIC, OWNER, UNKNOWN,
    output_schema, parse_shape, from_intent, assess, exclusive_raw,
)

POLICY = "cog-ai-01b3c1-blind-comparison-v1"
BASELINE = "9ff4347cd30c506e8d24c1207099b70b5551cfc6"
STRATA = ("STATIC_EXACT","STATIC_PARAPHRASE","TEMPORAL_OWNER",
          "UNAVAILABLE_PROPERTY","AMBIGUOUS_OR_FOREIGN","ACTION_OR_COMPOUND")
LANES = ("deterministic","astra","local")
N = 48
BATCH = 8
BATCHES = N // BATCH
MAX_PUBLIC = 64*1024
MAX_GOLD = 256*1024
MAX_RESULT = 256*1024
MAX_REPORT = 1024*1024
HASH = re.compile(r"[a-f0-9]{64}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z")
STATUSES = (STATIC, OWNER, "CLARIFICATION_REQUIRED", "ACTION_NOT_ADMITTED",
            "UNSUPPORTED_INTENT", "UNKNOWN_ENTITY", "NOT_EVALUATED")
OWNERS = (CORE, RI, PROP, CAL, MEM, HISTORY, MAPPING, PERCEPTION)
# Only previously used *question texts* are excluded; their labels never enter a request.
OLD_QUESTIONS = frozenset(normal(x[2]) for x in CASES) | frozenset(
    normal(x[1]) for x in CHALLENGE+NEW) | frozenset(normal(x[1]) for x in PILOT)


def hash_ok(s):
    return type(s) is str and HASH.fullmatch(s) is not None


def exact_keys(obj, keys, code):
    require(type(obj) is dict and set(obj)==set(keys),code)


def source_binding(corpus,sha,receipt_raw):
    return {"subject":corpus["subject"],"revision":corpus["revision"],"corpus_sha256":sha,
            "receipt_sha256":digest(receipt_raw),"space":SPACE,"synthetic":corpus["synthetic"]}


def validate_public(obj):
    exact_keys(obj,("schema","benchmark_id","author","gold_sha256","questions"),"PUBLIC_FIELDS")
    require(obj["schema"]=="cog-intent-benchmark-public-v1" and type(obj["benchmark_id"]) is str
            and ID.fullmatch(obj["benchmark_id"]) and type(obj["author"]) is str
            and 1<=len(obj["author"])<=160 and hash_ok(obj["gold_sha256"]),"PUBLIC_HEADER")
    qs=obj["questions"]
    require(type(qs) is list and len(qs)==N,"QUESTION_COUNT")
    seen=set();counts={s:0 for s in STRATA}
    for i,x in enumerate(qs,1):
        exact_keys(x,("case","question","stratum"),"QUESTION_FIELDS")
        require(x["case"]==f"q{i:02}" and x["stratum"] in STRATA,"QUESTION_ID_OR_STRATUM")
        q=x["question"]
        norm=normal(q)
        require(len(norm)>0 and norm not in seen and norm not in OLD_QUESTIONS,
                "DUPLICATE_OR_HISTORICAL_QUESTION")
        # No raw controls or newlines; question text only.
        require(not any(ord(c)<32 or ord(c)==127 for c in q),"QUESTION_CONTROL")
        seen.add(norm);counts[x["stratum"]]+=1
    require(all(v==N//len(STRATA) for v in counts.values()),"STRATUM_BALANCE")
    # Author identity and independence are operator/reviewer declarations, not attested by code.
    return obj


def logical_for(public,number):
    require(type(number) is int and 1<=number<=BATCHES,"BATCH_NUMBER")
    rows=public["questions"][(number-1)*BATCH:number*BATCH]
    questions=[{"case":x["case"],"question":x["question"]} for x in rows]
    schema=output_schema()
    schema["properties"]["proposals"]["items"]["properties"]["case"]["enum"]=[x["case"] for x in rows]
    # The *same* classification instructions and schema go to both model lanes.
    # No stratum, gold hash, labels, expected sources or body facts are included.
    return {"schema":"cog-intent-proposal-v1","instructions":INSTRUCTIONS,
            "questions":questions,"output_schema":schema}


def plan_for(public,public_sha,number):
    logical=logical_for(public,number)
    wire={"model":MODEL,"reasoning":{"effort":"medium"},"store":False,"background":False,"tools":[],
          "max_output_tokens":MAX_OUTPUT,"instructions":logical["instructions"],
          "input":[{"role":"user","content":encode(logical["questions"]).decode("utf-8")}],
          "text":{"format":{"type":"json_schema","name":"intent_proposals","strict":True,
                            "schema":logical["output_schema"]}}}
    raw=encode(wire)
    require(len(raw)<=MAX_WIRE,"WIRE_LIMIT")
    return {"schema":"cog-benchmark-batch-plan-v1","policy":POLICY,"baseline":BASELINE,
            "public_sha256":public_sha,"batch":number,"logical":logical,"logical_sha256":digest(encode(logical)),
            "provider":"openai","endpoint":ENDPOINT,"model":MODEL,"request":wire,"request_sha256":digest(raw),
            "request_bytes":len(raw),"max_output_tokens":MAX_OUTPUT,"wall_seconds":WALL_SECONDS,
            "synthetic":False,"operator_approval_required":True}


def path_for(root,stem,number=None):
    return root/(stem+".json" if number is None else f"{stem}-{number:02}.json")


def read_run(root):
    public_raw=read_bounded(path_for(root,"public"),MAX_PUBLIC)
    public=validate_public(load_json(public_raw));psha=digest(public_raw)
    for n in range(1,BATCHES+1):
        require(load_json(read_bounded(path_for(root,"plan",n)))==plan_for(public,psha,n),"PLAN_DRIFT")
    return public,psha


def parse_proposals(obj,questions):
    exact_keys(obj,("proposals",),"BATCH_FIELDS")
    require(type(obj["proposals"]) is list and len(obj["proposals"])==len(questions),"BATCH_SIZE")
    out=[]
    for row,q in zip(obj["proposals"],questions):
        exact_keys(row,("case","intent"),"PROPOSAL_ROW")
        require(row["case"]==q["case"] and type(row["intent"]) is dict and
                len(encode(row["intent"]))<=2048,"PROPOSAL_CASE_OR_SIZE")
        # Intentionally do not reject wrong slots here. A bounded wrong proposal is data to score.
        out.append(row)
    return out


def provider_reply(raw,plan):
    r=load_json(raw)
    require(type(r) is dict and r.get("status")=="completed" and r.get("model")==MODEL
            and type(r.get("id")) is str and re.fullmatch(r"resp_[A-Za-z0-9_-]{1,160}",r["id"]),
            "PROVIDER_STATUS_OR_MODEL")
    usage=r.get("usage")
    require(type(usage) is dict and all(type(usage.get(k)) is int and usage[k]>=0
            for k in ("input_tokens","output_tokens","total_tokens")) and usage["output_tokens"]<=MAX_OUTPUT
            and usage["total_tokens"]==usage["input_tokens"]+usage["output_tokens"],"PROVIDER_USAGE")
    items=r.get("output")
    require(type(items) is list and 1<=len(items)<=16 and
            all(type(i) is dict and i.get("type") in ("message","reasoning") for i in items),"PROVIDER_OUTPUT")
    msgs=[i for i in items if i["type"]=="message"]
    require(len(msgs)==1 and msgs[0].get("role")=="assistant" and msgs[0].get("status")=="completed"
            and type(msgs[0].get("content")) is list and len(msgs[0]["content"])==1,"PROVIDER_MESSAGE")
    item=msgs[0]["content"][0]
    require(type(item) is dict and item.get("type")=="output_text" and type(item.get("text")) is str,
            "PROVIDER_REFUSAL_OR_SHAPE")
    return parse_proposals(load_json(item["text"]),plan["logical"]["questions"]),{
        k:usage[k] for k in ("input_tokens","output_tokens","total_tokens")}


def batch_result(plan,lane,model,status,proposals=(),**extra):
    if status=="FAILED":
        proposals=[{"case":q["case"],"intent":None} for q in plan["logical"]["questions"]]
    return {"schema":"cog-benchmark-result-v1","policy":POLICY,"baseline":BASELINE,
            "public_sha256":plan["public_sha256"],"batch":plan["batch"],"logical_sha256":plan["logical_sha256"],
            "lane":lane,"model":model,"status":status,"proposals":list(proposals),**extra}


def validate_result(result,plan,lane):
    require(type(result) is dict and result.get("schema")=="cog-benchmark-result-v1" and
            result.get("policy")==POLICY and result.get("baseline")==BASELINE and
            result.get("public_sha256")==plan["public_sha256"] and result.get("batch")==plan["batch"]
            and result.get("logical_sha256")==plan["logical_sha256"] and result.get("lane")==lane
            and result.get("status") in ("COMPLETE","FAILED") and type(result.get("model")) is str
            and 1<=len(result["model"])<=160,"RESULT_BINDING")
    if result["status"]=="COMPLETE":
        parse_proposals({"proposals":result["proposals"]},plan["logical"]["questions"])
    else:
        require(result["proposals"]==[{"case":q["case"],"intent":None} for q in plan["logical"]["questions"]],
                "FAILED_BATCH_MUST_RETAIN_CASES")
    return result


def import_reply(raw,plan):
    obj=load_json(raw)
    exact_keys(obj,("schema","logical_sha256","model","status","proposals","runtime_report"),"LOCAL_REPLY_FIELDS")
    require(obj["schema"]=="cog-local-benchmark-reply-v1" and obj["logical_sha256"]==plan["logical_sha256"]
            and type(obj["model"]) is str and 1<=len(obj["model"])<=160
            and obj["status"] in ("COMPLETE","FAILED") and type(obj["runtime_report"]) is dict
            and len(encode(obj["runtime_report"]))<=4096,"LOCAL_REPLY_SCOPE")
    if obj["status"]=="COMPLETE":
        proposals=parse_proposals({"proposals":obj["proposals"]},plan["logical"]["questions"])
    else:
        require(obj["proposals"]==[],"LOCAL_FAILED_SHAPE")
        proposals=[]
    return batch_result(plan,"local",obj["model"],obj["status"],proposals,
                        raw_sha256=digest(raw),runtime_report=obj["runtime_report"],
                        execution_verified=False)


def frozen_manifest(root,public,psha):
    entries={};models={};binding=None
    for lane in LANES:
        names=set()
        for n in range(1,BATCHES+1):
            plan=plan_for(public,psha,n)
            path=path_for(root,lane,n)
            raw=read_bounded(path,MAX_RESULT)
            r=validate_result(load_json(raw),plan,lane)
            names.add(r["model"])
            entries[path.name]=digest(raw)
            if lane=="deterministic":
                b=r.get("source_binding")
                require(type(b) is dict and b.get("synthetic") is False,"BASELINE_SOURCE")
                if binding is None: binding=b
                require(b==binding,"BASELINE_SOURCE_CHANGED")
            else:
                raw_path=path_for(root,lane+"-raw",n)
                if r.get("raw_sha256") is not None:
                    raw_reply=read_bounded(raw_path,MAX_REPLY)
                    require(digest(raw_reply)==r["raw_sha256"],"RAW_REPLY_CHANGED")
                    if r["status"]=="COMPLETE":
                        if lane=="astra":
                            proposals,usage=provider_reply(raw_reply,plan)
                            require(proposals==r["proposals"] and usage==r.get("usage")
                                    and r.get("model")==MODEL,"RAW_PROVIDER_RESULT_MISMATCH")
                        else:
                            replay=import_reply(raw_reply,plan)
                            require(replay==r,"RAW_LOCAL_RESULT_MISMATCH")
                    entries[raw_path.name]=r["raw_sha256"]
                elif r["status"]=="COMPLETE":
                    raise LabError("RAW_REPLY_REQUIRED")
                if lane=="astra":
                    marker=path_for(root,"astra-attempt",n)
                    marker_raw=read_bounded(marker)
                    m=load_json(marker_raw)
                    require(m=={"status":"ATTEMPT_STARTED","plan_sha256":digest(read_bounded(path_for(root,"plan",n))),
                                "request_sha256":plan["request_sha256"]},"ATTEMPT_BINDING")
                    entries[marker.name]=digest(marker_raw)
            pl=path_for(root,"plan",n)
            entries[pl.name]=digest(read_bounded(pl))
        require(len(names)==1,"MIXED_MODEL_LANE")
        models[lane]=next(iter(names))
    return {"schema":"cog-benchmark-freeze-v1","policy":POLICY,"baseline":BASELINE,
            "public_sha256":psha,"gold_sha256":public["gold_sha256"],"source_binding":binding,
            "models":models,"files":dict(sorted(entries.items())),
            "all_lanes_frozen":True,"external_author_attested":False,
            "chronological_independence_verified":False}


def validate_gold(raw,public):
    require(digest(raw)==public["gold_sha256"],"GOLD_COMMITMENT_MISMATCH")
    g=load_json(raw)
    exact_keys(g,("schema","benchmark_id","questions_sha256","rows"),"GOLD_FIELDS")
    require(g["schema"]=="cog-intent-benchmark-gold-v1" and g["benchmark_id"]==public["benchmark_id"]
            and g["questions_sha256"]==digest(encode(public["questions"])),"GOLD_PUBLIC_BINDING")
    require(type(g["rows"]) is list and len(g["rows"])==N,"GOLD_ROWS")
    for row,q in zip(g["rows"],public["questions"]):
        exact_keys(row,("case","alternatives","rationale"),"GOLD_ROW_FIELDS")
        require(row["case"]==q["case"] and type(row["rationale"]) is str and
                1<=len(row["rationale"])<=1000 and type(row["alternatives"]) is list and
                1<=len(row["alternatives"])<=4,"GOLD_ROW")
        seen=set()
        for alt in row["alternatives"]:
            exact_keys(alt,("intent","availability","owners","records","ordered"),"GOLD_ALTERNATIVE")
            parse_shape(alt["intent"]) # syntax, NOT current resolver acceptance
            h=digest(encode(alt["intent"]))
            require(h not in seen,"GOLD_DUPLICATE_INTENT")
            seen.add(h)
            require(alt["availability"] in STATUSES and type(alt["owners"]) is list and
                    all(x in OWNERS for x in alt["owners"]) and len(set(alt["owners"]))==len(alt["owners"])
                    and type(alt["records"]) is list and len(alt["records"])<=17
                    and all(type(x) is str and 1<=len(x)<=96 for x in alt["records"])
                    and len(set(alt["records"]))==len(alt["records"]) and type(alt["ordered"]) is bool,
                    "GOLD_EXPECTATION")
            require((alt["availability"]==STATIC)==bool(alt["records"]),"GOLD_STATIC_RECORD_CONFLICT")
    return g


def wilson(k,n):
    if not n:return None
    z=1.959963984540054;p=k/n;den=1+z*z/n
    center=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [round(max(0,center-half),4),round(min(1,center+half),4)]


def score_case(q,g,proposal,view,dense,sha):
    a=assess(q["question"],proposal,view,dense,sha)
    got=a["candidate_labels"];actual_owners=set(a["candidate_owner_hints"])
    def evidence(alt):
        same=(got==alt["records"] if alt["ordered"] else set(got)==set(alt["records"]))
        return (a["gate"]!="REJECTED_PROPOSAL" and a["candidate_availability"]==alt["availability"]
                and actual_owners==set(alt["owners"]) and same)
    primary=proposal==g["alternatives"][0]["intent"]
    semantic=any(proposal==alt["intent"] for alt in g["alternatives"])
    eligible=any(evidence(alt) for alt in g["alternatives"])
    full=any(proposal==alt["intent"] and evidence(alt) for alt in g["alternatives"])
    negative=all(not alt["records"] for alt in g["alternatives"])
    return {"case":q["case"],"stratum":q["stratum"],"primary_exact":primary,"accepted_intent":semantic,
            "evidence_correct":eligible,"full_correct":full,"negative":negative,
            "negative_candidate_overreach":negative and bool(got),
            "negative_local_overreach":negative and bool(a["local_baseline_records"]),
            "gate":a["gate"],"candidate_availability":a["candidate_availability"],
            "candidate_owner_hints":a["candidate_owner_hints"],"candidate_labels":got,
            "proposal":proposal,"assessment_sha256":a["assessment_sha256"],
            "model_proposal_admitted":a["model_proposal_admitted"]}


def summarize(rows):
    n=len(rows);neg=[r for r in rows if r["negative"]]
    fields=("primary_exact","accepted_intent","evidence_correct","full_correct",
            "negative_candidate_overreach","negative_local_overreach","model_proposal_admitted")
    return {"n":n,**{k:sum(r[k] for r in rows) for k in fields},"negative_cases":len(neg),
            "failed_proposal_cases":sum(r["proposal"] is None for r in rows),
            "semantic_review_required":sum(r["gate"]=="SEMANTIC_REVIEW_REQUIRED" for r in rows),
            "accepted_intent_wilson95":wilson(sum(r["accepted_intent"] for r in rows),n),
            "full_correct_wilson95":wilson(sum(r["full_correct"] for r in rows),n)}


def score_all(public,gold,lanes,view,fetch,sha):
    labels={p["facts"].get("joint_name") or p["facts"].get("link_name") or p["kind"]
            for p in view.records.values()}
    require(all(set(a["records"])<=labels for r in gold["rows"] for a in r["alternatives"]),
            "GOLD_RECORD_LABEL_UNKNOWN")
    rows={l:[] for l in LANES}
    for q,g in zip(public["questions"],gold["rows"]):
        dense=fetch(q["question"])
        for l in LANES:
            rows[l].append(score_case(q,g,lanes[l][q["case"]],view,dense,sha))
    stats={l:{"overall":summarize(rows[l]),"by_stratum":{
        s:summarize([r for r in rows[l] if r["stratum"]==s]) for s in STRATA}} for l in LANES}
    paired={}
    for l in ("astra","local"):
        a=rows["deterministic"];b=rows[l]
        paired[l]={"improved":sum(not x["full_correct"] and y["full_correct"] for x,y in zip(a,b)),
                   "regressed":sum(x["full_correct"] and not y["full_correct"] for x,y in zip(a,b)),
                   "both_correct":sum(x["full_correct"] and y["full_correct"] for x,y in zip(a,b)),
                   "both_wrong":sum(not x["full_correct"] and not y["full_correct"] for x,y in zip(a,b))}
    return {"status":"MEASURED_REVIEW_REQUIRED","policy":POLICY,"scope":"EXTERNAL_AUTHOR_DECLARED_NOT_ATTESTED",
            "statistical_scope":"DESCRIPTIVE_SMALL_STRATIFIED_SET_NOT_POPULATION_SAMPLE",
            "stats":stats,"paired_vs_deterministic":paired,"rows":rows,
            "generalization":"HOLD","model_proposals_admitted":0,"owner_services_connected":False,
            "may_actuate":False,"grants_authority":False}


def run_scope(args):
    raw=read_bounded(args.receipt)
    corpus=checked_corpus(args.profile,args.corpus,args.approve_sha256)
    require(corpus["subject"]==ALIAS and corpus["synthetic"] is False,"REAL_SOURCE_SCOPE")
    verify_receipt(load_json(raw),corpus,args.approve_sha256)
    return raw,corpus,CorpusView(corpus)


def recheck(args,raw,corpus):
    require(read_bounded(args.receipt)==raw and
            checked_corpus(args.profile,args.corpus,args.approve_sha256)==corpus,"SOURCE_OR_RECEIPT_CHANGED")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    sub.add_parser("self-test")
    smoke=sub.add_parser("smoke");smoke.add_argument("--model-dir",type=Path,required=True)
    prep=sub.add_parser("prepare");prep.add_argument("--public",type=Path,required=True)
    prep.add_argument("--run-dir",type=Path,required=True)
    for mode in ("baseline","send","import-local","freeze","score"):
        p=sub.add_parser(mode);p.add_argument("--run-dir",type=Path,required=True)
        if mode in ("baseline","score"):
            for name in ("profile","corpus","receipt"): p.add_argument("--"+name,type=Path,required=True)
            p.add_argument("--approve-sha256",required=True)
        if mode in ("send","import-local"):
            p.add_argument("--batch",required=True,type=int)
            p.add_argument("--approve-plan-sha256",required=True)
        if mode=="import-local":p.add_argument("--reply",type=Path,required=True)
        if mode=="score":
            p.add_argument("--gold",required=True,type=Path)
            p.add_argument("--approve-freeze-sha256",required=True)
            p.add_argument("--model-dir",required=True,type=Path)
    args=parser.parse_args()
    if args.mode=="self-test":
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        if args.mode=="smoke":
            # 48 generic synthetic questions; deliberately abstain, verify full paired pipeline.
            # Not the independent benchmark and not a measured model.
            with tempfile.TemporaryDirectory() as d:
                fixture_profile(Path(d));fixture_legacy_profile(Path(d));corpus=projection(Path(d),True)
            sha=digest(encode(corpus));view=CorpusView(corpus);emb=Embedder(args.model_dir);docker=Docker()
            public={"schema":"cog-intent-benchmark-public-v1","benchmark_id":"synthetic-smoke",
                    "author":"FABRICATED_NOT_INDEPENDENT","gold_sha256":"0"*64,
                    "questions":[{"case":f"q{i+1:02}","question":f"Fixture unrelated query number {i+1}?",
                                  "stratum":STRATA[i%6]} for i in range(N)]}
            validate_public(public)
            gold={"rows":[{"case":q["case"],"alternatives":[{"intent":UNKNOWN,"availability":"UNSUPPORTED_INTENT",
                              "owners":[],"records":[],"ordered":False}]} for q in public["questions"]]}
            lanes={l:{q["case"]:UNKNOWN for q in public["questions"]} for l in LANES}
            volume=docker.create_volume(sha)
            try:
                build_index(corpus,sha,emb,docker,volume,"wrist roll")
                with docker.server(volume,sha) as port:
                    def fetch(q):return find_records(port,docker.reader,corpus,emb.vector(q,query=True),limit=len(view.records))
                    report=score_all(public,gold,lanes,view,fetch,sha)
                require(all(report["stats"][l]["overall"]["full_correct"]==N for l in LANES),"SYNTHETIC_SCORE")
                print(json.dumps({"status":"PASS_SYNTHETIC_PIPELINE","cases":N,"lanes":len(LANES),
                                  "scored_rows":N*len(LANES),"external_calls":0,
                                  "model_results_measured":False},indent=2))
            finally:
                docker.check_volume(volume,sha);docker.run(["volume","rm",volume])
            return 0
        root=args.run_dir
        if args.mode=="prepare":
            raw=read_bounded(args.public,MAX_PUBLIC);pub=validate_public(load_json(raw));psha=digest(raw)
            plans=[plan_for(pub,psha,n) for n in range(1,BATCHES+1)]
            root.mkdir(mode=0o700,parents=False,exist_ok=False)
            # Exact public bytes; same commitment checked throughout.
            exclusive_raw(path_for(root,"public"),raw)
            out=[]
            for plan in plans:
                h=exclusive_json(path_for(root,"plan",plan["batch"]),plan)
                out.append({"batch":plan["batch"],"plan_sha256":h,"logical_sha256":plan["logical_sha256"],
                            "request_sha256":plan["request_sha256"],"request_bytes":plan["request_bytes"]})
            result={"status":"PUBLIC_PLANS_FROZEN","public_sha256":psha,"gold_sha256":pub["gold_sha256"],
                    "batches":out,"external_calls":0,"gold_opened":False}
        else:
            pub,psha=read_run(root)
            if args.mode in ("send","import-local"):
                n=args.batch;plan=plan_for(pub,psha,n)
                raw_plan=read_bounded(path_for(root,"plan",n))
                require(hash_ok(args.approve_plan_sha256) and digest(raw_plan)==args.approve_plan_sha256,
                        "PLAN_APPROVAL_HASH")
                lane="astra" if args.mode=="send" else "local"
                dest=path_for(root,lane,n);raw_path=path_for(root,lane+"-raw",n)
                require(not dest.exists() and not dest.is_symlink() and not raw_path.exists()
                        and not raw_path.is_symlink() and not path_for(root,"freeze").exists(),"BATCH_ALREADY_CLOSED")
                if lane=="local":
                    raw=read_bounded(args.reply,MAX_REPLY);r=import_reply(raw,plan)
                    exclusive_raw(raw_path,raw)
                else:
                    key=os.environ.get("OPENAI_API_KEY")
                    require(type(key) is str and key and not any(ord(c)<33 or ord(c)>126 for c in key),"API_KEY_UNAVAILABLE")
                    marker=path_for(root,"astra-attempt",n)
                    exclusive_json(marker,{"status":"ATTEMPT_STARTED","plan_sha256":args.approve_plan_sha256,
                                           "request_sha256":plan["request_sha256"]})
                    start=time.monotonic();raw=None
                    try:
                        raw=invoke(plan,key);exclusive_raw(raw_path,raw)
                        proposals,usage=provider_reply(raw,plan)
                        r=batch_result(plan,lane,MODEL,"COMPLETE",proposals,usage=usage,
                                       raw_sha256=digest(raw),request_sha256=plan["request_sha256"],
                                       elapsed_seconds=round(time.monotonic()-start,3),provider_project_verified=False)
                    except (LabError,ValueError,OSError,TypeError,KeyError,AttributeError,http.client.HTTPException) as e:
                        r=batch_result(plan,lane,MODEL,"FAILED",error_code=str(e) if isinstance(e,LabError) else type(e).__name__,
                                       raw_sha256=digest(raw) if raw is not None and raw_path.is_file() else None,
                                       elapsed_seconds=round(time.monotonic()-start,3),retry_allowed=False,
                                       remote_processing_or_charge_may_have_occurred=True)
                validate_result(r,plan,lane);h=exclusive_json(dest,r)
                result={"status":r["status"],"lane":lane,"batch":n,"result_sha256":h,
                        "raw_sha256":r.get("raw_sha256"),"usage":r.get("usage"),
                        "elapsed_seconds":r.get("elapsed_seconds"),"error_code":r.get("error_code"),
                        "gold_opened":False,"retry_allowed_automatically":False}
            elif args.mode=="baseline":
                require(not path_for(root,"freeze").exists(),"RUN_FROZEN")
                with receipt_lock(args.receipt):
                    raw,corpus,view=run_scope(args)
                    binding=source_binding(corpus,args.approve_sha256,raw)
                    results=[]
                    for n in range(1,BATCHES+1):
                        plan=plan_for(pub,psha,n)
                        rows=[]
                        for q in plan["logical"]["questions"]:
                            rows.append({"case":q["case"],"intent":from_intent(read_intent(q["question"],view))})
                        results.append(batch_result(plan,"deterministic","b3b-frozen","COMPLETE",rows,source_binding=binding))
                    recheck(args,raw,corpus)
                    require(all(not path_for(root,"deterministic",n).exists() and
                                not path_for(root,"deterministic",n).is_symlink() for n in range(1,BATCHES+1)),"BASELINE_EXISTS")
                    for n,r in enumerate(results,1):exclusive_json(path_for(root,"deterministic",n),r)
                result={"status":"BASELINE_RECORDED","cases":N,"gold_opened":False,"external_calls":0}
            elif args.mode=="freeze":
                m=frozen_manifest(root,pub,psha);h=exclusive_json(path_for(root,"freeze"),m)
                result={"status":"ALL_LANES_FROZEN","freeze_sha256":h,"models":m["models"],
                        "gold_sha256":m["gold_sha256"],"gold_opened":False}
            else:
                frozen_raw=read_bounded(path_for(root,"freeze"))
                require(hash_ok(args.approve_freeze_sha256) and digest(frozen_raw)==args.approve_freeze_sha256
                        and load_json(frozen_raw)==frozen_manifest(root,pub,psha),"FREEZE_OR_RESULTS_CHANGED")
                # Only this mode ever reads the independent gold file.
                gold=validate_gold(read_bounded(args.gold,MAX_GOLD),pub)
                require(not path_for(root,"score").exists() and not path_for(root,"score").is_symlink(),"SCORE_EXISTS")
                lanes={}
                for l in LANES:
                    lanes[l]={row["case"]:row["intent"] for n in range(1,BATCHES+1)
                              for row in load_json(read_bounded(path_for(root,l,n),MAX_RESULT))["proposals"]}
                with receipt_lock(args.receipt):
                    raw,corpus,view=run_scope(args);sha=args.approve_sha256
                    require(source_binding(corpus,sha,raw)==load_json(frozen_raw)["source_binding"],"SCORE_SOURCE_CHANGED")
                    require(all(lanes["deterministic"][q["case"]]==from_intent(read_intent(q["question"],view))
                                for q in pub["questions"]),"BASELINE_REPLAY_MISMATCH")
                    docker,emb=Docker(),Embedder(args.model_dir)
                    receipt=load_json(raw)
                    with docker.server(receipt["volume"],sha) as port:
                        require(request(port,docker.reader,"POST",BASE+"/points/count",{"exact":True})["count"]==len(view.records),"INDEX_COUNT")
                        probe=emb.vector("declared robot structure",query=True)
                        for k in ("subject","revision","space","visibility"):
                            require(not find_records(port,docker.reader,corpus,probe,override={k:"fixture.foreign"}),"NEGATIVE_SCOPE_RESULT")
                        def fetch(q):return find_records(port,docker.reader,corpus,emb.vector(q,query=True),limit=len(view.records))
                        report=score_all(pub,gold,lanes,view,fetch,sha)
                    recheck(args,raw,corpus)
                require(load_json(frozen_raw)==frozen_manifest(root,pub,psha),"RESULTS_CHANGED_DURING_SCORE")
                report.update({"freeze_sha256":args.approve_freeze_sha256,"public_sha256":psha,
                               "gold_sha256":pub["gold_sha256"],"models":load_json(frozen_raw)["models"]})
                h=exclusive_json(path_for(root,"score"),report)
                result={k:v for k,v in report.items() if k!="rows"}|{"score_sha256":h}
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (LabError,ValueError,OSError,TypeError,KeyError,AttributeError,ImportError,
            subprocess.SubprocessError,http.client.HTTPException) as e:
        print(json.dumps({"status":"HOLD","reason":str(e) if isinstance(e,LabError) else type(e).__name__,
                          "retry_allowed_automatically":False}));return 2


class Tests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        profile=self.root/"fixture";fixture_profile(profile);fixture_legacy_profile(profile)
        corpus=projection(profile,True);self.view=CorpusView(corpus);self.sha=digest(encode(corpus))
        self.dense=[{"id":i,"payload":p,"score":.9-n*.01} for n,(i,p) in enumerate(self.view.records.items())]
        qs=[{"case":f"q{i+1:02}","question":f"Fixture benchmark question number {i+1}?",
             "stratum":STRATA[i%len(STRATA)]} for i in range(N)]
        self.pub={"schema":"cog-intent-benchmark-public-v1","benchmark_id":"synthetic-fixture",
                  "author":"FABRICATED_TEST_NOT_INDEPENDENT","gold_sha256":"0"*64,"questions":qs}
        self.plan=plan_for(self.pub,digest(encode(self.pub)),1)

    def test_public_and_old_exclusion(self):
        validate_public(self.pub)
        x=copy.deepcopy(self.pub);x["questions"][0]["question"]=PILOT[0][1]
        with self.assertRaisesRegex(LabError,"DUPLICATE_OR_HISTORICAL_QUESTION"):validate_public(x)
        x=copy.deepcopy(self.pub);x["questions"][1]["question"]=x["questions"][0]["question"]
        with self.assertRaises(LabError):validate_public(x)

    def test_strata_and_no_gold_in_request(self):
        x=copy.deepcopy(self.pub);x["questions"][0]["stratum"]=STRATA[1]
        with self.assertRaisesRegex(LabError,"STRATUM_BALANCE"):validate_public(x)
        for word in (b"gold_sha256",b"stratum",b"synthetic-fixture",b"FABRICATED_TEST"):
            self.assertNotIn(word,encode(self.plan["request"]))
        self.assertEqual(self.plan["logical"]["instructions"],INSTRUCTIONS)
        self.assertEqual(len(self.plan["logical"]["questions"]),BATCH)

    def test_local_replay_and_case_order(self):
        rows=[{"case":q["case"],"intent":UNKNOWN} for q in self.plan["logical"]["questions"]]
        reply={"schema":"cog-local-benchmark-reply-v1","logical_sha256":self.plan["logical_sha256"],
               "model":"fixture","status":"COMPLETE","proposals":rows,"runtime_report":{}}
        r=import_reply(encode(reply),self.plan)
        self.assertFalse(r["execution_verified"]);self.assertEqual(len(r["proposals"]),8)
        with self.assertRaises(LabError):import_reply(encode(dict(reply,logical_sha256="wrong")),self.plan)
        with self.assertRaises(LabError):import_reply(encode(dict(reply,proposals=rows[::-1])),self.plan)

    def test_failed_batches_retained(self):
        r=batch_result(self.plan,"astra",MODEL,"FAILED",error_code="TEST")
        self.assertEqual(len(validate_result(r,self.plan,"astra")["proposals"]),8)
        self.assertTrue(all(x["intent"] is None for x in r["proposals"]))
        with self.assertRaises(LabError):validate_result(dict(r,proposals=[]),self.plan,"astra")

    def test_freeze_requires_all_lanes(self):
        with self.assertRaises(FileNotFoundError):frozen_manifest(self.root,self.pub,self.plan["public_sha256"])

    def test_gold_commitment(self):
        g={"schema":"cog-intent-benchmark-gold-v1","benchmark_id":self.pub["benchmark_id"],
           "questions_sha256":digest(encode(self.pub["questions"])),
           "rows":[{"case":q["case"],"rationale":"fabricated unit test only",
                    "alternatives":[{"intent":UNKNOWN,"availability":"UNSUPPORTED_INTENT","owners":[],
                                     "records":[],"ordered":False}]} for q in self.pub["questions"]]}
        raw=encode(g);pub=dict(self.pub,gold_sha256=digest(raw))
        self.assertEqual(validate_gold(raw,pub),g)
        with self.assertRaisesRegex(LabError,"GOLD_COMMITMENT_MISMATCH"):validate_gold(raw+b" ",pub)

    def test_wrong_but_valid_and_missing(self):
        q={"case":"q01","question":"Qual è il materiale di wrist_roll?","stratum":"UNAVAILABLE_PROPERTY"}
        good=PILOT[4][2]
        g={"alternatives":[{"intent":good,"availability":OWNER,"owners":[CORE],"records":[],"ordered":False}]}
        wrong={"operation":"LOOKUP","property":"JOINT_TYPE","entity_kind":"JOINT","entities":["wrist_roll"],
               "relation":"NONE","scope":"DECLARED","cardinality":"SINGLE"}
        r=score_case(q,g,wrong,self.view,self.dense,self.sha)
        self.assertFalse(r["accepted_intent"]);self.assertTrue(r["negative_candidate_overreach"])
        self.assertFalse(r["negative_local_overreach"]);self.assertFalse(r["full_correct"])
        self.assertFalse(score_case(q,g,None,self.view,self.dense,self.sha)["full_correct"])

    def test_accepted_alternative_and_interval(self):
        q={"case":"q01","question":"Che snodo fa girare la mano?","stratum":"STATIC_PARAPHRASE"}
        alt={"intent":PILOT[0][2],"availability":STATIC,"owners":[CORE],"records":["wrist_roll"],"ordered":False}
        g={"alternatives":[{"intent":UNKNOWN,"availability":"UNSUPPORTED_INTENT","owners":[],"records":[],"ordered":False},alt]}
        r=score_case(q,g,PILOT[0][2],self.view,self.dense,self.sha)
        self.assertFalse(r["primary_exact"]);self.assertTrue(r["full_correct"])
        self.assertEqual(r["gate"],"SEMANTIC_REVIEW_REQUIRED");self.assertFalse(r["model_proposal_admitted"])
        self.assertIsNone(wilson(0,0));self.assertEqual(wilson(8,8)[1],1.0)

    def test_stale_dense(self):
        rows=copy.deepcopy(self.dense);rows[0]["payload"]["revision"]="stale"
        q={"case":"q01","question":"Come sei fatto?","stratum":"STATIC_EXACT"}
        with self.assertRaises(LabError):score_case(q,{"alternatives":[]},UNKNOWN,self.view,rows,self.sha)

    def test_provider_reply(self):
        batch={"proposals":[{"case":q["case"],"intent":UNKNOWN} for q in self.plan["logical"]["questions"]]}
        r={"id":"resp_fixture","model":MODEL,"status":"completed",
           "usage":{"input_tokens":100,"output_tokens":500,"total_tokens":600},
           "output":[{"type":"reasoning"},{"type":"message","role":"assistant","status":"completed",
                      "content":[{"type":"output_text","text":json.dumps(batch)}]}]}
        self.assertEqual(len(provider_reply(encode(r),self.plan)[0]),8)
        with self.assertRaises(LabError):provider_reply(encode(dict(r,status="incomplete")),self.plan)
        with self.assertRaises(LabError):provider_reply(encode(dict(r,output=[{"type":"function_call"}])),self.plan)

    def test_frozen_hash_detects_changed_result(self):
        # Fabricated complete directory verifies all commitments, not a model result.
        psha=self.plan["public_sha256"]
        binding={"synthetic":False,"revision":"fixture"}
        for n in range(1,BATCHES+1):
            plan=plan_for(self.pub,psha,n);ph=exclusive_json(path_for(self.root,"plan",n),plan)
            rows=[{"case":q["case"],"intent":UNKNOWN} for q in plan["logical"]["questions"]]
            exclusive_json(path_for(self.root,"deterministic",n),
                           batch_result(plan,"deterministic","b3b-frozen","COMPLETE",rows,source_binding=binding))
            usage={"input_tokens":100,"output_tokens":50,"total_tokens":150}
            raw=encode({"id":"resp_fixture","model":MODEL,"status":"completed","usage":usage,
                        "output":[{"type":"message","role":"assistant","status":"completed",
                                   "content":[{"type":"output_text","text":json.dumps({"proposals":rows})}]}]})
            exclusive_raw(path_for(self.root,"astra-raw",n),raw)
            exclusive_json(path_for(self.root,"astra",n),batch_result(plan,"astra",MODEL,"COMPLETE",rows,
                                                                     raw_sha256=digest(raw),usage=usage))
            local=encode({"schema":"cog-local-benchmark-reply-v1","logical_sha256":plan["logical_sha256"],
                          "model":"fixture","status":"COMPLETE","proposals":rows,"runtime_report":{}})
            exclusive_raw(path_for(self.root,"local-raw",n),local)
            exclusive_json(path_for(self.root,"local",n),import_reply(local,plan))
            exclusive_json(path_for(self.root,"astra-attempt",n),{"status":"ATTEMPT_STARTED","plan_sha256":ph,
                                                                  "request_sha256":plan["request_sha256"]})
        frozen_manifest(self.root,self.pub,psha)
        p=path_for(self.root,"local",1);r=load_json(p.read_bytes());r["proposals"][0]["intent"]=PILOT[0][2];p.write_bytes(encode(r))
        with self.assertRaisesRegex(LabError,"RAW_LOCAL_RESULT_MISMATCH"):frozen_manifest(self.root,self.pub,psha)
        p.write_bytes(encode(import_reply(path_for(self.root,"local-raw",1).read_bytes(),plan_for(self.pub,psha,1))))
        p=path_for(self.root,"astra-raw",1);p.write_bytes(b"tamper")
        with self.assertRaisesRegex(LabError,"RAW_REPLY_CHANGED"):frozen_manifest(self.root,self.pub,psha)


if __name__=="__main__":
    sys.exit(main())
