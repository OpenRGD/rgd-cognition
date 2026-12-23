#!/usr/bin/env python3
"""B.3C.2A.8 — R1 execution, results freeze and guarded reveal.

Preserve the accepted scorer. One read-only local source capture, six explicit
provider attempts at most, exact-byte custody, no retries or automatic gold reveal.
"""
import argparse
from contextlib import contextmanager
import copy
from datetime import datetime, timezone
import fcntl
import http.client
import json
import math
import os
from pathlib import Path
import re
import signal
import ssl
import stat
import subprocess
import sys
import tempfile
import time
import unittest

from cog_local_knowledge import (
    BASE, Docker, Embedder, LabError, build_index, digest, encode, find_records,
    fixture_profile, fixture_legacy_profile, load_json, projection, read_bounded,
    request, require,
)
from cog_hybrid_retrieval import CorpusView, normal, receipt_lock
import cog_independent_benchmark as old
import cog_benchmark_protocol_r1 as r1

POLICY="cog-r1-two-lane-execution-v1-candidate"
APPROVED_HEAD="dfcc10aa0a9dc3550117a56eb0943b32db2447dd"
METHOD_SHA="d03d38f9f3212e9a7bfe082c351fd5a57dc1d8f1025637e90923fbfd86f52b49"
ROOT=Path(__file__).resolve().parents[1]
FILES=("scripts/cog_benchmark_runner_r1.py","docs/COG-AI-01B3C2A8-INDEPENDENT-EXECUTION.md",
       ".github/workflows/cog-ai-01b3c2a8.yml")
N=r1.N;BATCH=r1.BATCH;BATCHES=r1.BATCHES
MAX_REPLY=old.MAX_REPLY
MAX_ARTIFACT=4*1024*1024
ENDPOINT="https://api.openai.com/v1/responses"
MODEL=r1.MODEL
WALL_SECONDS=60
TERMINAL=("COMPLETE","FAILED_CONFIRMED","FAILED_UNCERTAIN","NOT_SENT")
PROBE_CASES=(
    "Describe base_link.",
    "Quale tipo di giunto è shoulder_lift?",
    "What is the current position of elbow_flex?",
    "Qual è il materiale di wrist_roll?",
    "Quale articolazione del polso?",
    "Ruota il polso.",
    "What do you remember?",
    "Qual è il materiale di phantom_servo?",
)


def now():
    return datetime.now(timezone.utc).isoformat()


def timestamp(x):
    require(type(x) is str and len(x)<=64,"TIMESTAMP")
    try:
        d=datetime.fromisoformat(x.replace("Z","+00:00"))
        require(d.tzinfo is not None,"TIMESTAMP_ZONE")
        return d
    except (ValueError,TypeError):
        raise LabError("TIMESTAMP")


def identifier(x):
    return type(x) is str and 0<len(x)<=1024 and not any(ord(c)<32 for c in x)


def finite_time(x):
    return type(x) in (int,float) and math.isfinite(x) and x>=0


def hash_ok(x):
    return old.hash_ok(x)


def git_head():
    def git(*args):
        return subprocess.check_output(["git","-C",str(ROOT),*args],text=True,timeout=10).strip()
    h=git("rev-parse","HEAD")
    require(re.fullmatch(r"[a-f0-9]{40}",h) is not None,"EXECUTION_HEAD")
    require(not git("status","--porcelain","--untracked-files=no"),"TRACKED_SOURCE_DIRTY")
    return h


def protocol():
    method=r1.protocol()
    require(method["protocol_sha256"]==METHOD_SHA,"APPROVED_METHOD_DRIFT")
    x={"schema":POLICY,"approved_methodology_head":APPROVED_HEAD,
       "methodology_sha256":METHOD_SHA,"methodology":method,
       "execution_content_sha256":{p:digest((ROOT/p).read_bytes()) for p in FILES},
       "lanes":list(r1.LANES),"batch_count":BATCHES,"case_count":N,
       "provider":{"endpoint":ENDPOINT,"model":MODEL,"max_request_bytes":r1.MAX_WIRE,
                   "max_output_tokens":r1.MAX_OUTPUT,"max_total_output_tokens":BATCHES*r1.MAX_OUTPUT,
                   "max_response_bytes":MAX_REPLY,"local_deadline_seconds":WALL_SECONDS,
                   "store":False,"background":False,"tools":[],"retry":False},
       "source_policy":"ONE_APPROVED_CORPUS_RECEIPT_COMPLETE_QDRANT_READ_CAPTURE_AND_REPLAY",
       "failure_policy":"TERMINAL_PROVIDER_FAILURE_RETAINED; UNCERTAIN_STOPS; EXPLICIT_CLOSE_REMAINDER",
       "freeze_policy":"EXCLUSIVE_FILES_CONTENT_MANIFEST_AND_EXTERNALLY_ACKNOWLEDGED_HASH",
       "required_dispatch_gates":["B1","B2","B3","B4","B6","EXACT_BATCH_APPROVAL"],
       "required_reveal_gates":["BOTH_LANES_FROZEN","B5_EXACT_ACK"],
       "external_receipts_not_identity_or_TIMESTAMP_attestation":True,
       "activation":"HOLD_FINAL_DIGEST_RECONFIRMATION_AND_EXTERNAL_GATES",
       "real_benchmark_executed":False,"local_model_admitted":False}
    x["protocol_sha256"]=digest(encode(x))
    return x


def author_packet():
    p=r1.author_packet()
    p["protocol_sha256"]=protocol()["protocol_sha256"]
    return p


def read(path,maximum=MAX_ARTIFACT):
    return read_bounded(Path(path),maximum)


def obj(path,maximum=MAX_ARTIFACT):
    return load_json(read(path,maximum))


def write_raw(path,raw,maximum=MAX_ARTIFACT):
    require(type(raw) is bytes and len(raw)<=maximum,"ARTIFACT_SIZE")
    path=Path(path)
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as stream:
        stream.write(raw);stream.flush();os.fsync(stream.fileno())
    # Make the directory entry durable as well. This is local custody, not WORM.
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)
    return digest(raw)


def write(path,value):
    return write_raw(path,encode(value)+b"\n")


def name(root,stem,n=None):
    return old.path_for(root,stem,n)


def private(root):
    root=Path(os.path.abspath(root));s=root.lstat()
    require(root.resolve()==root and stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid()
            and stat.S_IMODE(s.st_mode)==0o700,"PRIVATE_RUN_DIRECTORY")
    return root


@contextmanager
def locked(root):
    root=private(root)
    fd=os.open(root/".lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        require(stat.S_ISREG(os.fstat(fd).st_mode),"LOCK_FILE")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield root
    finally:
        os.close(fd)


def questions(public,n):
    require(type(n) is int and 1<=n<=BATCHES,"BATCH_NUMBER")
    return public["questions"][(n-1)*BATCH:n*BATCH]


def validate_public(raw,proto,synthetic=False):
    p=r1.validate_public(raw,proto=proto)
    # Keep the new transport fixtures out of any real author set as well.
    banned={normal(q) for q in PROBE_CASES}
    banned|={normal(f"R1 plumbing fixture item number {i+1}?") for i in range(N)}
    for q in p["questions"]:
        text=q["question"]
        require(0<len(text)<=384 and not any(ord(c)<32 or ord(c)==127 for c in text),"QUESTION_CONTROL_OR_LENGTH")
        if not synthetic:require(normal(text) not in banned,"EXECUTION_FIXTURE_OVERLAP")
    if not synthetic:
        require(p["author"]!="FABRICATED_FIXTURE" and "synthetic-fixture" not in p["benchmark_id"],"SYNTHETIC_PUBLIC_FORBIDDEN")
    return p


def check_admission(a,public_raw,public,manifest,head,binding,synthetic=False):
    old.exact_keys(a,("schema","decision","head","protocol_sha256","methodology_sha256",
        "public_sha256","gold_sha256","questions_sha256","source_binding","reviewer","review_reference",
        "execution_frozen_at","gold_committed_at","public_delivered_at","gates","b6","synthetic"),"ADMISSION_FIELDS")
    require(a["schema"]=="cog-r1-execution-admission-v1" and a["decision"]=="GO_EXECUTION"
        and a["head"]==head and a["protocol_sha256"]==manifest["protocol_sha256"]
        and a["methodology_sha256"]==METHOD_SHA and a["public_sha256"]==digest(public_raw)
        and a["gold_sha256"]==public["gold_sha256"] and a["questions_sha256"]==digest(encode(public["questions"]))
        and a["source_binding"]==binding and a["synthetic"] is synthetic and binding["synthetic"] is synthetic
        and identifier(a["reviewer"]) and identifier(a["review_reference"]),"ADMISSION_BINDING")
    require(timestamp(a["execution_frozen_at"])<=timestamp(a["gold_committed_at"])<=timestamp(a["public_delivered_at"]),
            "ADMISSION_ORDER")
    old.exact_keys(a["gates"],("B1","B2","B3","B4","B6"),"ADMISSION_GATES")
    for gate in a["gates"].values():
        old.exact_keys(gate,("status","reference"),"GATE_FIELDS")
        require(gate["status"]=="PASS" and identifier(gate["reference"]),"GATE_NOT_PASSED")
    v=a["b6"]
    old.exact_keys(v,("probe_sha256","budget_reference","max_calls","max_total_output_tokens","max_request_bytes"),"B6_FIELDS")
    require(hash_ok(v["probe_sha256"]) and identifier(v["budget_reference"]) and v["max_calls"]==BATCHES
        and v["max_total_output_tokens"]==BATCHES*r1.MAX_OUTPUT and v["max_request_bytes"]==r1.MAX_WIRE,
        "B6_BUDGET_BINDING")
    return a


def plan_for(state,p,n):
    wire=r1.wire_for(questions(p,n));raw=encode(wire)
    return {"schema":"cog-r1-execution-batch-plan-v1","policy":POLICY,
        "head":state["head"],"protocol_sha256":state["protocol_sha256"],
        "public_sha256":state["public_sha256"],"source_binding":state["source_binding"],
        "admission_sha256":state["admission_sha256"],"batch":n,
        "questions_sha256":digest(encode(questions(p,n))),"request":wire,
        "request_sha256":digest(raw),"request_bytes":len(raw),"endpoint":ENDPOINT,
        "model":MODEL,"max_output_tokens":r1.MAX_OUTPUT,"wall_seconds":WALL_SECONDS,
        "synthetic":state["synthetic"],"operator_approval_required":True}


def prepare(root,public_raw,admission_raw,approved,binding,head,synthetic=False):
    m=protocol();require(hash_ok(approved) and digest(admission_raw)==approved,"ADMISSION_APPROVAL_HASH")
    p=validate_public(public_raw,m["protocol_sha256"],synthetic)
    a=check_admission(load_json(admission_raw),public_raw,p,m,head,binding,synthetic)
    state={"schema":"cog-r1-execution-state-v1","policy":POLICY,"head":head,
        "protocol_sha256":m["protocol_sha256"],"methodology_sha256":METHOD_SHA,
        "public_sha256":digest(public_raw),"gold_sha256":p["gold_sha256"],
        "admission_sha256":approved,"source_binding":binding,"synthetic":synthetic}
    root=Path(os.path.abspath(root));root.mkdir(mode=0o700,parents=False,exist_ok=False);private(root)
    write_raw(name(root,"public"),public_raw,old.MAX_PUBLIC)
    write_raw(name(root,"admission"),admission_raw)
    write(name(root,"protocol"),m);write(name(root,"state"),state)
    plans=[]
    for n in range(1,BATCHES+1):
        plan=plan_for(state,p,n);h=write(name(root,"plan",n),plan)
        plans.append({"batch":n,"plan_sha256":h,"request_sha256":plan["request_sha256"],"bytes":plan["request_bytes"]})
    return {"status":"PREPARED","run_dir":str(root),"protocol_sha256":m["protocol_sha256"],
            "public_sha256":state["public_sha256"],"plans":plans,"external_calls":0,"gold_opened":False}


def read_run(root,head,synthetic=False):
    m=protocol();state=obj(name(root,"state"))
    old.exact_keys(state,("schema","policy","head","protocol_sha256","methodology_sha256","public_sha256",
                         "gold_sha256","admission_sha256","source_binding","synthetic"),"STATE_FIELDS")
    require(state["schema"]=="cog-r1-execution-state-v1" and state["policy"]==POLICY and
        state["head"]==head and state["protocol_sha256"]==m["protocol_sha256"]
        and state["methodology_sha256"]==METHOD_SHA and state["synthetic"] is synthetic
        and obj(name(root,"protocol"))==m,"RUN_HEAD_PROTOCOL_SCOPE")
    raw=read(name(root,"public"),old.MAX_PUBLIC);p=validate_public(raw,m["protocol_sha256"],synthetic)
    adm=read(name(root,"admission"))
    require(digest(raw)==state["public_sha256"] and p["gold_sha256"]==state["gold_sha256"]
        and digest(adm)==state["admission_sha256"],"PUBLIC_OR_ADMISSION_DRIFT")
    check_admission(load_json(adm),raw,p,m,head,state["source_binding"],synthetic)
    for n in range(1,BATCHES+1):
        require(obj(name(root,"plan",n))==plan_for(state,p,n),"PLAN_DRIFT")
    return state,p


def ensure_open(root):
    require(not name(root,"freeze").exists() and not name(root,"freeze").is_symlink(),"RUN_ALREADY_FROZEN")


def dense_read(port,docker,corpus,view,emb):
    require(request(port,docker.reader,"POST",BASE+"/points/count",{"exact":True})["count"]==len(view.records),"INDEX_COUNT")
    probe=emb.vector("declared robot structure",query=True)
    for k in ("subject","revision","space","visibility"):
        require(not find_records(port,docker.reader,corpus,probe,override={k:"fixture.foreign"}),"NEGATIVE_SCOPE_RESULT")
    def fetch(q):
        rows=find_records(port,docker.reader,corpus,emb.vector(q,query=True),limit=len(view.records))
        view.dense_ids(rows)
        return rows
    return fetch


@contextmanager
def real_source(args,query=False):
    with receipt_lock(args.receipt):
        raw,corpus,view=old.run_scope(args)
        r1.check_inventory(view)
        binding=old.source_binding(corpus,args.approve_sha256,raw)
        def recheck():
            old.recheck(args,raw,corpus)
        if query:
            emb,docker=Embedder(args.model_dir),Docker()
            with docker.server(load_json(raw)["volume"],args.approve_sha256) as port:
                yield binding,view,dense_read(port,docker,corpus,view,emb),recheck
        else:
            yield binding,view,None,recheck
        recheck()


def plan_hash(root,n):
    return digest(read(name(root,"plan",n)))


def baseline_capture(root,state,p,view,fetch,recheck):
    ensure_open(root);r1.check_inventory(view)
    require(not name(root,"baseline-start").exists(),"BASELINE_ALREADY_STARTED")
    start={"schema":"cog-r1-baseline-start-v1","public_sha256":state["public_sha256"],
           "source_binding":state["source_binding"],"head":state["head"]}
    sh=write(name(root,"baseline-start"),start)
    files={}
    for n in range(1,BATCHES+1):
        rows=[]
        for q in questions(p,n):
            begin=time.perf_counter_ns();dense=fetch(q["question"]);view.dense_ids(dense)
            retrieval=(time.perf_counter_ns()-begin)/1e6
            begin=time.perf_counter_ns()
            e,receipt=r1.deterministic_envelope(q["question"],view,dense,state["source_binding"]["corpus_sha256"])
            interpret=(time.perf_counter_ns()-begin)/1e6
            rows.append({"case":q["case"],"question_sha256":digest(q["question"].encode("utf-8")),
                         "dense":dense,"envelope":e,"routing_receipt":receipt,
                         "retrieval_ms":round(retrieval,6),"interpretation_ms":round(interpret,6)})
        x={"schema":"cog-r1-deterministic-batch-v1","batch":n,"plan_sha256":plan_hash(root,n),
           "source_binding":state["source_binding"],"rows":rows}
        path=name(root,"deterministic",n);files[path.name]=write(path,x)
    recheck()
    complete={"schema":"cog-r1-baseline-complete-v1","start_sha256":sh,"files":files,
              "source_binding":state["source_binding"],"cases":N}
    h=write(name(root,"baseline-complete"),complete)
    return {"status":"DETERMINISTIC_CAPTURED","cases":N,"baseline_sha256":h,"external_calls":0}


def baseline_files(root,state,p,view=None):
    start_raw=read(name(root,"baseline-start"));start=load_json(start_raw)
    require(start=={"schema":"cog-r1-baseline-start-v1","public_sha256":state["public_sha256"],
                    "source_binding":state["source_binding"],"head":state["head"]},"BASELINE_START_DRIFT")
    out=[];files={}
    for n in range(1,BATCHES+1):
        path=name(root,"deterministic",n);raw=read(path);b=load_json(raw);files[path.name]=digest(raw)
        old.exact_keys(b,("schema","batch","plan_sha256","source_binding","rows"),"DETERMINISTIC_BATCH_FIELDS")
        require(b["schema"]=="cog-r1-deterministic-batch-v1" and b["batch"]==n and b["plan_sha256"]==plan_hash(root,n)
                and b["source_binding"]==state["source_binding"] and len(b["rows"])==BATCH,"DETERMINISTIC_BATCH_BINDING")
        for q,row in zip(questions(p,n),b["rows"]):
            old.exact_keys(row,("case","question_sha256","dense","envelope","routing_receipt","retrieval_ms","interpretation_ms"),"DETERMINISTIC_ROW")
            require(row["case"]==q["case"] and row["question_sha256"]==digest(q["question"].encode("utf-8"))
                    and finite_time(row["retrieval_ms"]) and finite_time(row["interpretation_ms"]),"DETERMINISTIC_CASE_BINDING")
            if view is not None:
                view.dense_ids(row["dense"])
                e,receipt=r1.deterministic_envelope(q["question"],view,row["dense"],state["source_binding"]["corpus_sha256"])
                # Python tuples in the inherited receipt become JSON arrays.
                # Compare the exact canonical wire representation, not container
                # types; all field values and commitments remain checked.
                require(encode(e)==encode(row["envelope"]) and
                        encode(receipt)==encode(row["routing_receipt"]),"DETERMINISTIC_REPLAY_MISMATCH")
            out.append(row)
    require(obj(name(root,"baseline-complete"))=={"schema":"cog-r1-baseline-complete-v1",
        "start_sha256":digest(start_raw),"files":files,"source_binding":state["source_binding"],"cases":N},
        "BASELINE_COMPLETE_DRIFT")
    require(len(out)==N,"BASELINE_DENOMINATOR")
    return out


def terminal_metadata(raw):
    r=load_json(raw)
    require(type(r) is dict and r.get("status") in ("completed","incomplete","failed","cancelled")
            and r.get("model")==MODEL and type(r.get("id")) is str
            and re.fullmatch(r"resp_[A-Za-z0-9_-]{1,160}",r["id"]),"PROVIDER_TERMINAL_METADATA")
    u=r.get("usage")
    require(type(u) is dict and all(type(u.get(k)) is int and u[k]>=0 for k in ("input_tokens","output_tokens","total_tokens"))
            and u["output_tokens"]<=r1.MAX_OUTPUT and u["total_tokens"]==u["input_tokens"]+u["output_tokens"],"PROVIDER_USAGE")
    return r,{k:u[k] for k in ("input_tokens","output_tokens","total_tokens")}


def parse_rows(response,cases):
    require(response["status"]=="completed","PROVIDER_NOT_COMPLETE")
    items=response.get("output")
    require(type(items) is list and 1<=len(items)<=16 and
        all(type(i) is dict and i.get("type") in ("message","reasoning") for i in items),"PROVIDER_OUTPUT")
    msgs=[i for i in items if i["type"]=="message"]
    require(len(msgs)==1 and msgs[0].get("role")=="assistant" and msgs[0].get("status")=="completed"
            and type(msgs[0].get("content")) is list and len(msgs[0]["content"])==1,"PROVIDER_MESSAGE")
    item=msgs[0]["content"][0]
    require(type(item) is dict and item.get("type")=="output_text" and type(item.get("text")) is str,"PROVIDER_REFUSAL_OR_SHAPE")
    o=load_json(item["text"]);old.exact_keys(o,("proposals",),"BATCH_FIELDS")
    require(type(o["proposals"]) is list and len(o["proposals"])==len(cases),"BATCH_SIZE")
    out=[]
    for row,c in zip(o["proposals"],cases):
        old.exact_keys(row,("case","intent","disposition","reason"),"PROPOSAL_ROW")
        require(row["case"]==c and type(row["intent"]) is dict and len(encode(row["intent"]))<=2048
                and type(row["disposition"]) is str and len(row["disposition"])<=128
                and type(row["reason"]) is str and len(row["reason"])<=128,"PROPOSAL_CASE_OR_SIZE")
        # Wrong enum, slots or disposition are semantic data, not repaired.
        out.append({"case":c,"envelope":{k:row[k] for k in ("intent","disposition","reason")}})
    return out


def null_rows(cases):
    return [{"case":c,"envelope":None} for c in cases]


def error_code(e):
    return str(e) if isinstance(e,LabError) else type(e).__name__


def classify_raw(http_status,raw,cases,elapsed):
    out={"status":"FAILED_UNCERTAIN","http_status":http_status,"raw_sha256":digest(raw),
         "elapsed_seconds":elapsed,"usage":None,"response_id":None,"reported_model":None,
         "rows":null_rows(cases),"error_code":None}
    if http_status!=200:
        out["error_code"]="API_HTTP_"+str(http_status)
        return out
    try:
        r,u=terminal_metadata(raw)
    except (LabError,ValueError,TypeError,KeyError,AttributeError) as e:
        out["error_code"]=error_code(e);return out
    out.update({"usage":u,"response_id":r["id"],"reported_model":r["model"],"status":"FAILED_CONFIRMED"})
    try:
        out["rows"]=parse_rows(r,cases);out["status"]="COMPLETE"
    except (LabError,ValueError,TypeError,KeyError,AttributeError) as e:
        out["error_code"]=error_code(e)
    return out


def post(plan,key):
    # Same fixed TLS/one-attempt pattern as the existing #32 adapter, with the
    # R1-approved larger request/output limits; never use its old 8 KiB sender.
    require(plan["endpoint"]==ENDPOINT and plan["model"]==MODEL and
        type(key) is str and bool(key) and all(33<=ord(c)<=126 for c in key),"API_SCOPE_OR_KEY")
    wire=encode(plan["request"])
    require(len(wire)<=r1.MAX_WIRE and digest(wire)==plan["request_sha256"]
            and plan["request"]["model"]==MODEL and plan["request"]["max_output_tokens"]==r1.MAX_OUTPUT
            and plan["request"]["tools"]==[] and plan["request"]["store"] is False
            and plan["request"]["background"] is False,"API_WIRE")
    def expired(_sig,_frame):raise LabError("API_LOCAL_DEADLINE")
    previous=signal.signal(signal.SIGALRM,expired);conn=None
    signal.setitimer(signal.ITIMER_REAL,WALL_SECONDS)
    try:
        conn=http.client.HTTPSConnection("api.openai.com",443,timeout=WALL_SECONDS,context=ssl.create_default_context())
        conn.request("POST","/v1/responses",body=wire,headers={"Content-Type":"application/json","Authorization":"Bearer "+key})
        response=conn.getresponse();raw=response.read(MAX_REPLY+1)
        require(len(raw)<=MAX_REPLY,"RESPONSE_LIMIT")
        return response.status,raw
    finally:
        signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,previous)
        if conn is not None:conn.close()


def attempt_record(plan_sha,plan,synthetic):
    return {"schema":"cog-r1-attempt-v1","status":"ATTEMPT_STARTED","plan_sha256":plan_sha,
            "request_sha256":plan["request_sha256"],"synthetic_transport":synthetic}


def run_attempt(marker,raw_path,result_path,plan,approved,cases,transport,synthetic=False):
    require(not result_path.exists() and not raw_path.exists(),"ATTEMPT_ALREADY_CLOSED")
    # Exclusive durable marker precedes any provider call. If interrupted,
    # explicit stop seals all remaining cases; never retry the same plan.
    write(marker,attempt_record(approved,plan,synthetic))
    start=time.monotonic()
    try:
        code,raw=transport(plan)
        require(type(code) is int and 100<=code<=599 and type(raw) is bytes and len(raw)<=MAX_REPLY,"TRANSPORT_RESPONSE")
    except (LabError,OSError,ValueError,TypeError,KeyError,AttributeError,http.client.HTTPException) as e:
        r={"status":"FAILED_UNCERTAIN","http_status":None,"raw_sha256":None,
           "elapsed_seconds":round(time.monotonic()-start,6),"usage":None,"response_id":None,"reported_model":None,
           "rows":null_rows(cases),"error_code":error_code(e)}
    else:
        # Persistence errors are NOT interpreted as provider failures. Marker
        # persists and freeze is blocked until explicit interruption disposition.
        write_raw(raw_path,raw,MAX_REPLY)
        r=classify_raw(code,raw,cases,round(time.monotonic()-start,6))
    result={"schema":"cog-r1-provider-result-v1","plan_sha256":approved,
            "request_sha256":plan["request_sha256"],"synthetic_transport":synthetic,**r}
    write(result_path,result)
    return result


def provider_paths(root,n):
    return name(root,"astra-attempt",n),name(root,"astra-raw",n),name(root,"astra-result",n)


def verify_result(root,state,p,n):
    plan=plan_for(state,p,n);ph=plan_hash(root,n)
    marker,raw_path,path=provider_paths(root,n);r=obj(path)
    require(r["schema"]=="cog-r1-provider-result-v1" and r["plan_sha256"]==ph
            and r["request_sha256"]==plan["request_sha256"] and r["synthetic_transport"] is state["synthetic"]
            and r["status"] in TERMINAL,"PROVIDER_RESULT_BINDING")
    cases=[q["case"] for q in questions(p,n)]
    if r["status"]=="NOT_SENT" or r.get("error_code")=="OPERATOR_CLOSED_INTERRUPTED_ATTEMPT":
        stop=obj(name(root,"stop"))
        require(n in stop["closed_batches"] and r["stop_sha256"]==digest(read(name(root,"stop"))),"STOP_BINDING")
        if r["status"]=="NOT_SENT":
            require(not marker.exists() and not raw_path.exists() and r["error_code"]=="OPERATOR_NOT_SENT","NOT_SENT_ARTIFACT")
        else:
            require(obj(marker)==attempt_record(ph,plan,state["synthetic"]),"INTERRUPTED_MARKER")
            require(r["raw_sha256"]==(digest(read(raw_path,MAX_REPLY)) if raw_path.exists() else None),"INTERRUPTED_RAW")
        require(r["rows"]==null_rows(cases) and r["usage"] is None and r["elapsed_seconds"] is None,
                "STOP_RESULT_SHAPE")
    else:
        require(obj(marker)==attempt_record(ph,plan,state["synthetic"]),"ATTEMPT_DRIFT")
        require(finite_time(r["elapsed_seconds"]),"PROVIDER_TIMING")
        if r["raw_sha256"] is not None:
            raw=read(raw_path,MAX_REPLY)
            expected={"schema":"cog-r1-provider-result-v1","plan_sha256":ph,"request_sha256":plan["request_sha256"],
                "synthetic_transport":state["synthetic"],**classify_raw(r["http_status"],raw,cases,r["elapsed_seconds"])}
            require(r==expected,"RAW_PROVIDER_REPLAY_MISMATCH")
        else:
            require(not raw_path.exists() and r["status"]=="FAILED_UNCERTAIN" and r["rows"]==null_rows(cases)
                and r["usage"] is None and r["http_status"] is None and identifier(r["error_code"]),"UNCERTAIN_RESULT")
    return r


def send_batch(root,state,p,n,approved,transport):
    ensure_open(root);require(not name(root,"stop").exists(),"RUN_STOPPED")
    baseline_files(root,state,p)
    plan=plan_for(state,p,n);ph=plan_hash(root,n)
    require(hash_ok(approved) and approved==ph,"PLAN_APPROVAL_HASH")
    for i in range(1,n):
        prev=verify_result(root,state,p,i)
        require(prev["status"] in ("COMPLETE","FAILED_CONFIRMED"),"PREVIOUS_ATTEMPT_UNCERTAIN_STOP")
    for i in range(n,BATCHES+1):
        require(not any(x.exists() or x.is_symlink() for x in provider_paths(root,i)),"ATTEMPT_ORDER_OR_DUPLICATE")
    marker,raw_path,result=provider_paths(root,n)
    r=run_attempt(marker,raw_path,result,plan,ph,[q["case"] for q in questions(p,n)],transport,state["synthetic"])
    verify_result(root,state,p,n)
    return {"status":r["status"],"batch":n,"usage":r["usage"],"elapsed_seconds":r["elapsed_seconds"],
            "error_code":r["error_code"],"result_sha256":digest(read(result)),"raw_sha256":r["raw_sha256"],
            "may_continue":r["status"] in ("COMPLETE","FAILED_CONFIRMED"),"retry":False}


def stop_remaining(root,state,p,reference):
    ensure_open(root);require(identifier(reference) and not name(root,"stop").exists(),"STOP_REFERENCE_OR_ALREADY_STOPPED")
    missing=[]
    for n in range(1,BATCHES+1):
        marker,raw_path,path=provider_paths(root,n)
        if path.exists():verify_result(root,state,p,n)
        else:
            require(marker.exists() or not raw_path.exists(),"RAW_WITHOUT_ATTEMPT")
            missing.append(n)
    require(bool(missing),"NO_REMAINING_BATCHES")
    h=write(name(root,"stop"),{"schema":"cog-r1-stop-v1","reference":reference,
        "public_sha256":state["public_sha256"],"closed_batches":missing,"retry":False})
    for n in missing:
        marker,raw_path,path=provider_paths(root,n);plan=plan_for(state,p,n);ph=plan_hash(root,n)
        interrupted=marker.exists()
        if interrupted:require(obj(marker)==attempt_record(ph,plan,state["synthetic"]),"INTERRUPTED_MARKER")
        write(path,{"schema":"cog-r1-provider-result-v1","plan_sha256":ph,"request_sha256":plan["request_sha256"],
            "synthetic_transport":state["synthetic"],"status":"FAILED_UNCERTAIN" if interrupted else "NOT_SENT",
            "http_status":None,"raw_sha256":digest(read(raw_path,MAX_REPLY)) if raw_path.exists() else None,
            "elapsed_seconds":None,"usage":None,"response_id":None,"reported_model":None,
            "rows":null_rows([q["case"] for q in questions(p,n)]),
            "error_code":"OPERATOR_CLOSED_INTERRUPTED_ATTEMPT" if interrupted else "OPERATOR_NOT_SENT","stop_sha256":h})
    return {"status":"REMAINDER_CLOSED","closed_batches":missing,"stop_sha256":h}


def frozen(root,state,p,view):
    det=baseline_files(root,state,p,view)
    results=[verify_result(root,state,p,n) for n in range(1,BATCHES+1)]
    # Do not let an uncertain attempt be followed by another dispatched batch.
    stopped=False
    for r in results:
        if stopped:require(r["status"]=="NOT_SENT","DISPATCH_AFTER_STOP")
        if r["status"] in ("FAILED_UNCERTAIN","NOT_SENT"):stopped=True
    expected=[name(root,s) for s in ("state","public","admission","protocol","baseline-start","baseline-complete")]
    for n in range(1,BATCHES+1):
        expected.extend((name(root,"plan",n),name(root,"deterministic",n),name(root,"astra-result",n)))
        expected.extend(x for x in provider_paths(root,n)[:2] if x.exists())
    if name(root,"stop").exists():expected.append(name(root,"stop"))
    files={x.name:digest(read(x)) for x in expected}
    # All experiment artifacts are accounted for; external acknowledgement and
    # score may be added after freeze, never alter its covered files.
    allowed=set(files)|{".lock","freeze.json","reveal-ack.json","score.json"}
    require(all(x.name in allowed for x in root.iterdir()),"UNEXPECTED_RUN_ARTIFACT")
    return {"schema":"cog-r1-results-freeze-v1","policy":POLICY,"head":state["head"],
        "protocol_sha256":state["protocol_sha256"],"methodology_sha256":METHOD_SHA,
        "public_sha256":state["public_sha256"],"gold_sha256":state["gold_sha256"],
        "source_binding":state["source_binding"],"admission_sha256":state["admission_sha256"],
        "synthetic":state["synthetic"],"files":dict(sorted(files.items())),
        "deterministic_cases":len(det),"astra_cases":sum(len(r["rows"]) for r in results),
        "astra_batches":[{"batch":i+1,"status":r["status"],"raw_sha256":r["raw_sha256"]} for i,r in enumerate(results)],
        "technical_failure_cases":BATCH*sum(r["status"]!="COMPLETE" for r in results),
        "uncertain_batches":[i+1 for i,r in enumerate(results) if r["status"]=="FAILED_UNCERTAIN"],
        "all_lanes_closed":True,"local_content_commitment_not_worm":True,
        "gold_opened":False,"external_freeze_acknowledged":False}


def freeze(root,state,p,view,recheck):
    ensure_open(root);m=frozen(root,state,p,view);recheck()
    h=write(name(root,"freeze"),m)
    return {"status":"RESULTS_FROZEN","freeze_sha256":h,"technical_failure_cases":m["technical_failure_cases"],
            "astra_batches":m["astra_batches"],"uncertain_batches":m["uncertain_batches"],"gold_opened":False}


def verify_freeze(root,state,p,view,approved):
    raw=read(name(root,"freeze"))
    require(hash_ok(approved) and digest(raw)==approved,"FREEZE_APPROVAL_HASH")
    m=load_json(raw);require(m==frozen(root,state,p,view),"FROZEN_RESULTS_CHANGED")
    return m


def check_reveal(raw,approved,m,freeze_sha):
    require(hash_ok(approved) and digest(raw)==approved,"REVEAL_ACK_APPROVAL")
    a=load_json(raw)
    old.exact_keys(a,("schema","decision","freeze_sha256","head","protocol_sha256","public_sha256",
        "gold_sha256","reviewer","reference","acknowledged_at","accepted_uncertain_batches","synthetic"),"REVEAL_ACK_FIELDS")
    require(a["schema"]=="cog-r1-reveal-ack-v1" and a["decision"]=="GO_GOLD_REVEAL"
        and a["freeze_sha256"]==freeze_sha and all(a[k]==m[k] for k in ("head","protocol_sha256","public_sha256","gold_sha256","synthetic"))
        and identifier(a["reviewer"]) and identifier(a["reference"])
        and a["accepted_uncertain_batches"]==m["uncertain_batches"],"REVEAL_ACK_BINDING")
    timestamp(a["acknowledged_at"])
    return a


def score(root,state,p,view,freeze_sha,ack_raw,ack_sha,gold_loader,recheck):
    require(not name(root,"score").exists(),"SCORE_ALREADY_EXISTS")
    m=verify_freeze(root,state,p,view,freeze_sha)
    check_reveal(ack_raw,ack_sha,m,freeze_sha)
    ack_path=name(root,"reveal-ack")
    if ack_path.exists():require(read(ack_path)==ack_raw,"REVEAL_ACK_CHANGED")
    else:write_raw(ack_path,ack_raw)
    # The first and only read of gold bytes in the operational runner is here.
    g=r1.validate_gold(gold_loader(),p,view)
    det=baseline_files(root,state,p,view)
    results=[verify_result(root,state,p,n) for n in range(1,BATCHES+1)]
    astra=[row for r in results for row in r["rows"]]
    require(len(det)==len(astra)==len(g["rows"])==N,"SCORE_DENOMINATOR")
    rows={l:[] for l in (*r1.LANES,"always_unknown_control")};oracle=[]
    sha=state["source_binding"]["corpus_sha256"]
    for q,gt,d,a in zip(p["questions"],g["rows"],det,astra):
        require(q["case"]==d["case"]==a["case"],"SCORE_CASE_ORDER")
        dense=d["dense"]
        rows[r1.LANES[0]].append(r1.score_case(q,gt,d["envelope"],view,dense,sha,d["routing_receipt"]))
        rows[r1.LANES[1]].append(r1.score_case(q,gt,a["envelope"],view,dense,sha))
        rows["always_unknown_control"].append(r1.score_case(q,gt,r1.envelope(copy.deepcopy(r1.UNKNOWN),"ABSTAIN","UNRESOLVED_LANGUAGE"),view,dense,sha))
        oracle.append(r1.gold_resolver_audit([gt],view,dense))
    require(all(not x["model_proposal_admitted"] and not x["answer_admitted"] and not x["may_actuate"]
        for lane in rows.values() for x in lane),"SCORE_AUTHORITY")
    a,b=rows[r1.LANES[0]],rows[r1.LANES[1]]
    usages=[r["usage"] for r in results if r["usage"] is not None]
    report={"schema":"cog-r1-execution-score-v1","policy":POLICY,
        "status":"SCORED_REVIEW_REQUIRED","head":state["head"],"protocol_sha256":state["protocol_sha256"],
        "public_sha256":state["public_sha256"],"gold_sha256":state["gold_sha256"],
        "freeze_sha256":freeze_sha,"reveal_ack_sha256":ack_sha,"synthetic":state["synthetic"],
        "primary_endpoint":r1.PRIMARY,"paired":r1.paired_counts(a,b,"normalized_semantic_success"),
        "paired_without_reason":r1.paired_counts(a,b,"normalized_semantic_success_without_reason"),
        "stats":{l:r1.summarize(v) for l,v in rows.items()},
        "grouped":{l:{field:{key:r1.summarize([x for x in v if x[field]==key])
                             for key in sorted({x[field] for x in v})}
                       for field in ("stratum","language","subtype","error_severity")} for l,v in rows.items()},
        "gold_resolver_oracle":{"alternatives":sum(x["alternatives"] for x in oracle),
             "correct":sum(x["correct"] for x in oracle),"divergences":[d for x in oracle for d in x["divergences"]],
             "labels_unchanged":True},
        "timing_usage":{"deterministic_retrieval_ms_sum":round(sum(x["retrieval_ms"] for x in det),6),
            "deterministic_interpretation_ms_sum":round(sum(x["interpretation_ms"] for x in det),6),
            "astra_batch_seconds":[r["elapsed_seconds"] for r in results],
            "reported_usage":{k:sum(u[k] for u in usages) for k in ("input_tokens","output_tokens","total_tokens")},
            "usage_reported_batches":len(usages),"uncertain_batches":m["uncertain_batches"],
            "reported_usage_not_billing_attestation":True},
        "rows":rows,"generalization":"HOLD","answer_admitted":False,"model_proposal_admitted":False,
        "external_reviewer_identity_attested":False}
    recheck();verify_freeze(root,state,p,view,freeze_sha)
    h=write(name(root,"score"),report)
    return {"status":report["status"],"score_sha256":h,"synthetic":state["synthetic"],
        "paired":report["paired"],"paired_without_reason":report["paired_without_reason"],
        "stats":report["stats"],"timing_usage":report["timing_usage"],
        "gold_resolver_oracle":report["gold_resolver_oracle"],"generalization":"HOLD"}


def probe_plan(head):
    qs=[{"case":c,"question":q} for c,q in zip(r1.all_cases()[:BATCH],PROBE_CASES)]
    wire=r1.wire_for(qs);raw=encode(wire)
    return {"schema":"cog-r1-b6-synthetic-probe-v1","head":head,"protocol_sha256":protocol()["protocol_sha256"],
        "endpoint":ENDPOINT,"model":MODEL,"request":wire,"request_sha256":digest(raw),"request_bytes":len(raw),
        "cases":[q["case"] for q in qs],"max_output_tokens":r1.MAX_OUTPUT,"wall_seconds":WALL_SECONDS,
        "scope":"KNOWN_DEVELOPMENT_QUESTIONS_PROVIDER_FEASIBILITY_ONLY","operator_approval_required":True}


def synthetic_inputs(m):
    pr,gr=r1.synthetic_files();p=load_json(pr);g=load_json(gr)
    g["protocol_sha256"]=m["protocol_sha256"];gr=encode(g)+b"\n"
    p["protocol_sha256"]=m["protocol_sha256"];p["gold_sha256"]=digest(gr)
    return encode(p)+b"\n",gr


def fabricated_admission(public_raw,p,m,head,binding):
    t="2026-12-01T00:00:00+00:00"
    return {"schema":"cog-r1-execution-admission-v1","decision":"GO_EXECUTION",
        "head":head,"protocol_sha256":m["protocol_sha256"],"methodology_sha256":METHOD_SHA,
        "public_sha256":digest(public_raw),"gold_sha256":p["gold_sha256"],
        "questions_sha256":digest(encode(p["questions"])),"source_binding":binding,
        "reviewer":"FABRICATED_TEST_ONLY","review_reference":"SYNTHETIC_NOT_APPROVAL",
        "execution_frozen_at":t,"gold_committed_at":t,"public_delivered_at":t,
        "gates":{g:{"status":"PASS","reference":"FABRICATED"} for g in ("B1","B2","B3","B4","B6")},
        "b6":{"probe_sha256":"0"*64,"budget_reference":"FABRICATED","max_calls":BATCHES,
              "max_total_output_tokens":BATCHES*r1.MAX_OUTPUT,"max_request_bytes":r1.MAX_WIRE},"synthetic":True}


def fabricated_reply(plan,status="completed"):
    qs=load_json(plan["request"]["input"][0]["content"])
    payload={"proposals":[{"case":q["case"],**r1.envelope(copy.deepcopy(r1.UNKNOWN),"ABSTAIN","UNRESOLVED_LANGUAGE")} for q in qs]}
    return encode({"id":"resp_synthetic_fixture","model":MODEL,"status":status,
        "usage":{"input_tokens":100,"output_tokens":200,"total_tokens":300},
        "output":[{"type":"message","role":"assistant","status":"completed",
                   "content":[{"type":"output_text","text":json.dumps(payload)}]}]})


def smoke(model_dir):
    head=git_head();m=protocol()
    with tempfile.TemporaryDirectory() as d:
        base=Path(d);profile=base/"fixture";fixture_profile(profile);fixture_legacy_profile(profile)
        corpus=projection(profile,True);sha=digest(encode(corpus));view=CorpusView(corpus);r1.check_inventory(view)
        docker= Docker();emb=Embedder(model_dir);volume=docker.create_volume(sha)
        try:
            build_index(corpus,sha,emb,docker,volume,"wrist roll")
            binding=old.source_binding(corpus,sha,encode({"synthetic":True,"volume":volume}))
            pub_raw,gold_raw=synthetic_inputs(m);p=validate_public(pub_raw,m["protocol_sha256"],True)
            ar=encode(fabricated_admission(pub_raw,p,m,head,binding))+b"\n"
            root=base/"run";prepare(root,pub_raw,ar,digest(ar),binding,head,True)
            with locked(root):
                state,p=read_run(root,head,True)
                with docker.server(volume,sha) as port:
                    baseline_capture(root,state,p,view,dense_read(port,docker,corpus,view,emb),lambda:None)
                # Same result writer/parser, no network: three successes, one
                # terminal incomplete batch, one uncertain transport failure,
                # one not sent. All 48 remain in the denominator.
                for n in range(1,5):
                    result=send_batch(root,state,p,n,plan_hash(root,n),
                        lambda plan,n=n:(200,fabricated_reply(plan,"incomplete" if n==4 else "completed")))
                    require(result["status"]==("FAILED_CONFIRMED" if n==4 else "COMPLETE"),"SYNTHETIC_RESULT_STATUS")
                def interrupted(_):raise LabError("FABRICATED_TIMEOUT")
                require(send_batch(root,state,p,5,plan_hash(root,5),interrupted)["status"]=="FAILED_UNCERTAIN","SYNTHETIC_TIMEOUT")
                try:send_batch(root,state,p,6,plan_hash(root,6),lambda _: (_ for _ in ()).throw(AssertionError("unexpected dispatch")))
                except LabError as e:require(str(e)=="PREVIOUS_ATTEMPT_UNCERTAIN_STOP","SYNTHETIC_STOP_GATE")
                else:raise LabError("SYNTHETIC_STOP_NOT_ENFORCED")
                stop_remaining(root,state,p,"FABRICATED_STOP_REFERENCE")
                f=freeze(root,state,p,view,lambda:None);fh=f["freeze_sha256"]
                fm=verify_freeze(root,state,p,view,fh)
                # Detect raw artifact change independently of its parsed result.
                path=name(root,"astra-raw",1);original=read(path);path.write_bytes(original+b" ")
                try:verify_freeze(root,state,p,view,fh)
                except LabError:pass
                else:raise LabError("SYNTHETIC_TAMPER_NOT_DETECTED")
                path.write_bytes(original)
                ack={"schema":"cog-r1-reveal-ack-v1","decision":"GO_GOLD_REVEAL",
                    "freeze_sha256":fh,**{k:fm[k] for k in ("head","protocol_sha256","public_sha256","gold_sha256","synthetic")},
                    "reviewer":"FABRICATED_TEST_ONLY","reference":"SYNTHETIC_FREEZE_ACK",
                    "acknowledged_at":now(),"accepted_uncertain_batches":fm["uncertain_batches"]}
                ar=encode(ack)+b"\n";bad=dict(ack,freeze_sha256="0"*64);br=encode(bad)
                def must_not_read():raise AssertionError("gold read before exact acknowledgement")
                try:score(root,state,p,view,fh,br,digest(br),must_not_read,lambda:None)
                except LabError:pass
                else:raise LabError("SYNTHETIC_REVEAL_GATE")
                scored=score(root,state,p,view,fh,ar,digest(ar),lambda:gold_raw,lambda:None)
                require(scored["stats"][r1.LANES[0]]["normalized_semantic_success"]==48
                    and scored["stats"][r1.LANES[1]]["normalized_semantic_success"]==24
                    and scored["stats"][r1.LANES[1]]["technical_failure"]==24
                    and scored["paired"]["regressed"]==24,"SYNTHETIC_END_TO_END")
                require(scored["paired"]==scored["paired_without_reason"],"SYNTHETIC_REASON_FREE")
                return {"status":"PASS_B1_SYNTHETIC_END_TO_END","head":head,"protocol_sha256":m["protocol_sha256"],
                        "methodology_sha256":METHOD_SHA,"deterministic_cases":48,"astra_cases":48,"control_cases":48,
                        "actual_qdrant_queries":48,"frozen_batches":f["astra_batches"],
                        "technical_failure_cases":24,"paired":scored["paired"],"freeze_sha256":fh,
                        "score_sha256":scored["score_sha256"],"freeze_tamper_detected":True,
                        "wrong_ack_blocks_gold":True,"external_calls":0,"model_results_measured":False,
                        "B6":"HOLD_ACTUAL_PROVIDER_PROBE","independent_input_used":False}
        finally:
            docker.check_volume(volume,sha);docker.run(["volume","rm",volume])


class Tests(unittest.TestCase):
    def test_exact_protocol_and_probe(self):
        m=protocol();h=m.pop("protocol_sha256");self.assertEqual(digest(encode(m)),h)
        self.assertEqual(m["methodology_sha256"],METHOD_SHA)
        plan=probe_plan("0"*40)
        self.assertEqual(plan["request_sha256"],digest(encode(plan["request"])))
        self.assertEqual(plan["request"]["max_output_tokens"],4096)
        self.assertEqual(len(plan["cases"]),8)
        self.assertEqual(author_packet()["protocol_sha256"],h)

    def test_provider_parser_keeps_semantic_errors(self):
        plan=probe_plan("0"*40);cases=plan["cases"]
        raw=fabricated_reply(plan)
        self.assertEqual(classify_raw(200,raw,cases,1)["status"],"COMPLETE")
        self.assertEqual(classify_raw(200,fabricated_reply(plan,"incomplete"),cases,1)["status"],"FAILED_CONFIRMED")
        self.assertEqual(classify_raw(500,b"{}",cases,1)["status"],"FAILED_UNCERTAIN")
        x=load_json(raw);payload=load_json(x["output"][0]["content"][0]["text"])
        payload["proposals"][0]["reason"]="WRONG_BUT_RETAINED"
        x["output"][0]["content"][0]["text"]=json.dumps(payload)
        r=classify_raw(200,encode(x),cases,1)
        self.assertEqual(r["status"],"COMPLETE");self.assertEqual(r["rows"][0]["envelope"]["reason"],"WRONG_BUT_RETAINED")
        payload["proposals"].reverse();x["output"][0]["content"][0]["text"]=json.dumps(payload)
        self.assertEqual(classify_raw(200,encode(x),cases,1)["status"],"FAILED_CONFIRMED")

    def test_exclusive_attempt_no_retry(self):
        plan=probe_plan("0"*40);ph=digest(encode(plan));calls=[]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a,b,c=[root/x for x in ("attempt","raw","result")]
            def transport(_):calls.append(1);return 200,fabricated_reply(plan)
            run_attempt(a,b,c,plan,ph,plan["cases"],transport,True)
            with self.assertRaises((LabError,FileExistsError)):
                run_attempt(a,b,c,plan,ph,plan["cases"],transport,True)
            self.assertEqual(len(calls),1)

    def test_admission_not_transferable(self):
        m=protocol();pr,_=synthetic_inputs(m);p=validate_public(pr,m["protocol_sha256"],True)
        binding={"synthetic":True};a=fabricated_admission(pr,p,m,"0"*40,binding)
        check_admission(a,pr,p,m,"0"*40,binding,True)
        with self.assertRaises(LabError):check_admission(a,pr,p,m,"1"*40,binding,True)
        a["gates"]["B6"]["status"]="HOLD"
        with self.assertRaises(LabError):check_admission(a,pr,p,m,"0"*40,binding,True)
        with self.assertRaises(LabError):validate_public(pr,m["protocol_sha256"],False)


def add_source(p,model=False):
    for k in ("profile","corpus","receipt"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--approve-sha256",required=True)
    if model:p.add_argument("--model-dir",type=Path,required=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest="mode",required=True)
    for mode in ("self-test","protocol","author-packet"):sub.add_parser(mode)
    smoke_p=sub.add_parser("smoke");smoke_p.add_argument("--model-dir",type=Path,required=True)
    src=sub.add_parser("source");add_source(src)
    for mode in ("prepare","baseline","send","stop","freeze","score"):
        p=sub.add_parser(mode);p.add_argument("--run-dir",type=Path,required=True)
        if mode in ("prepare","baseline","freeze","score"):add_source(p,mode=="baseline")
        if mode=="prepare":
            p.add_argument("--public",type=Path,required=True);p.add_argument("--admission",type=Path,required=True)
            p.add_argument("--approve-admission-sha256",required=True)
        if mode=="send":
            p.add_argument("--batch",type=int,required=True);p.add_argument("--approve-plan-sha256",required=True)
        if mode=="stop":p.add_argument("--reference",required=True)
        if mode=="score":
            p.add_argument("--gold",type=Path,required=True);p.add_argument("--approve-freeze-sha256",required=True)
            p.add_argument("--reveal-ack",type=Path,required=True);p.add_argument("--approve-reveal-ack-sha256",required=True)
    for mode in ("probe-prepare","probe-send"):
        p=sub.add_parser(mode);p.add_argument("--probe-dir",type=Path,required=True)
        if mode=="probe-send":p.add_argument("--approve-plan-sha256",required=True)
    args=parser.parse_args();os.umask(0o077)
    if args.mode=="self-test":
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        if args.mode=="protocol":result=protocol()
        elif args.mode=="author-packet":result=author_packet()
        elif args.mode=="smoke":result=smoke(args.model_dir)
        elif args.mode=="source":
            with real_source(args) as (binding,view,fetch,recheck):result=binding
        else:
            head=git_head()
            if args.mode=="probe-prepare":
                root=Path(os.path.abspath(args.probe_dir));root.mkdir(mode=0o700,parents=False,exist_ok=False);private(root)
                plan=probe_plan(head);h=write(root/"plan.json",plan)
                result={"status":"REVIEW_REQUIRED","plan_sha256":h,"plan":plan,"external_calls":0}
            elif args.mode=="probe-send":
                with locked(args.probe_dir) as root:
                    plan=probe_plan(head);raw=read(root/"plan.json")
                    require(obj(root/"plan.json")==plan and hash_ok(args.approve_plan_sha256)
                        and digest(raw)==args.approve_plan_sha256,"PROBE_APPROVAL_OR_PLAN_DRIFT")
                    key=os.environ.get("OPENAI_API_KEY")
                    require(type(key) is str and key and all(33<=ord(c)<=126 for c in key),"API_KEY_UNAVAILABLE")
                    r=run_attempt(root/"attempt.json",root/"response.json",root/"result.json",plan,args.approve_plan_sha256,
                                  plan["cases"],lambda p:post(p,key))
                    result={"status":"PROBE_MEASURED_REVIEW_REQUIRED","provider_status":r["status"],
                        "head":head,"protocol_sha256":plan["protocol_sha256"],"plan_sha256":args.approve_plan_sha256,
                        "request_bytes":plan["request_bytes"],"usage":r["usage"],"elapsed_seconds":r["elapsed_seconds"],
                        "raw_sha256":r["raw_sha256"],"result_sha256":digest(read(root/"result.json")),
                        "error_code":r["error_code"],"external_calls":1,"B6_admitted":False,"retry":False}
                    result["probe_sha256"]=write(root/"probe-report.json",result)
            elif args.mode=="prepare":
                with real_source(args) as (binding,view,fetch,recheck):
                    result=prepare(args.run_dir,read(args.public,old.MAX_PUBLIC),read(args.admission),
                                   args.approve_admission_sha256,binding,head)
            else:
                with locked(args.run_dir) as root:
                    state,p=read_run(root,head)
                    if args.mode=="send":
                        key=os.environ.get("OPENAI_API_KEY")
                        require(type(key) is str and key and all(33<=ord(c)<=126 for c in key),"API_KEY_UNAVAILABLE")
                        result=send_batch(root,state,p,args.batch,args.approve_plan_sha256,lambda plan:post(plan,key))
                    elif args.mode=="stop":result=stop_remaining(root,state,p,args.reference)
                    else:
                        with real_source(args,args.mode=="baseline") as (binding,view,fetch,recheck):
                            require(binding==state["source_binding"],"REAL_SOURCE_BINDING_CHANGED")
                            if args.mode=="baseline":result=baseline_capture(root,state,p,view,fetch,recheck)
                            elif args.mode=="freeze":result=freeze(root,state,p,view,recheck)
                            else:
                                result=score(root,state,p,view,args.approve_freeze_sha256,read(args.reveal_ack),
                                    args.approve_reveal_ack_sha256,lambda:read(args.gold,old.MAX_GOLD),recheck)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (LabError,OSError,ValueError,TypeError,KeyError,AttributeError,ImportError,subprocess.SubprocessError,http.client.HTTPException) as e:
        print(json.dumps({"status":"HOLD","reason":error_code(e),"retry_automatically":False},ensure_ascii=False));return 2


if __name__=="__main__":
    sys.exit(main())
