#!/usr/bin/env python3
"""COG-AI-01C: private interactive read-only knowledge playground.

One existing source, existing intent contract, existing resolver and provider
transport. Not a service admission or an operational response authority.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import tempfile
import time
from uuid import uuid4

from cog_local_knowledge import LabError, digest, encode, require, load_json
from cog_hybrid_retrieval import normal
from cog_model_assisted_intent import assess, check_slots, eligible, STATIC, OWNER
import cog_benchmark_protocol_r1 as r1
import cog_benchmark_runner_r1 as runner

POLICY="cog-ai-01c-readonly-playground-v1-candidate"
CASE="q01"
STATIC_DISPOSITION="STATIC_DECLARATION_PREVIEW"
SAFE_LOCAL=("STATIC_LOCAL_CANDIDATE","OWNER_EVIDENCE_REQUIRED",
            "CLARIFICATION_REQUIRED","ACTION_NOT_ADMITTED")
HARD_ABSTENTION=("FOREIGN_ENTITY","UNSUPPORTED_COMPOUND_OR_NEGATION","UNSUPPORTED_LANGUAGE_OR_FORM")
NO_AUTHORITY={"answer_admitted":False,"model_proposal_admitted":False,
              "semantic_fidelity_verified":False,"physical_identity_verified":False,
              "canonical_verified":False,"current_observation":False,
              "owner_services_connected":False,"memory_connected":False,
              "work_admitted":False,"may_actuate":False,"grants_authority":False}


def label(record):
    f=record["facts"]
    return f.get("joint_name") or f.get("link_name") or record["kind"]


def provider_plan(question,binding,turn_id):
    """Same R1 shared contract and transport, exactly one independent question."""
    normal(question)
    qs=[{"case":CASE,"question":question}]
    wire={"model":r1.MODEL,"reasoning":{"effort":"medium"},"store":False,
          "background":False,"tools":[],"max_output_tokens":r1.MAX_OUTPUT,
          "instructions":r1.instructions(),
          "input":[{"role":"user","content":encode(qs).decode("utf-8")}],
          "text":{"format":{"type":"json_schema","name":"intent_proposals","strict":True,
                            "schema":r1.schema_for([CASE])}}}
    raw=encode(wire)
    require(len(raw)<=r1.MAX_WIRE,"PLAYGROUND_WIRE_LIMIT")
    return {"schema":"cog-interactive-provider-plan-v1-candidate","policy":POLICY,
            "turn_id":turn_id,"question_sha256":digest(question.encode("utf-8")),
            "source_binding":binding,"endpoint":runner.ENDPOINT,"model":r1.MODEL,
            "request":wire,"request_sha256":digest(raw),"request_bytes":len(raw),
            "max_output_tokens":r1.MAX_OUTPUT,"wall_seconds":runner.WALL_SECONDS,
            "operator_approval_required":True,"provider_disclosure_authorized":False}


def prepare_turn(question,binding,view,dense,turn_id):
    normal(question);view.dense_ids(dense)
    envelope,receipt=r1.deterministic_envelope(question,view,dense,binding["corpus_sha256"])
    r1.check_envelope(envelope);check_slots(envelope["intent"],view)
    # Only existing supported routes bypass the model. Known hard refusals
    # retain their reason and never become a paid provider dispatch.
    use_provider=(receipt["disposition"] not in SAFE_LOCAL and
                  envelope["reason"] not in HARD_ABSTENTION)
    plan=provider_plan(question,binding,turn_id) if use_provider else None
    return {"schema":"cog-interactive-turn-v1-candidate","policy":POLICY,
            "turn_id":turn_id,"question":question,
            "question_sha256":digest(question.encode("utf-8")),
            "source_binding":binding,"local_envelope":envelope,
            "local_receipt":receipt,"provider_candidate":use_provider,
            "provider_plan":plan,**NO_AUTHORITY}


def display_facts(intent,decision,view):
    """Only resolver-selected IDs and property-specific fields. No LLM prose."""
    prop=intent["property"]
    rows=[]
    for ident in decision.ids:
        p=view.records[ident];f=p["facts"]
        if decision.required_fields:
            selected={k:f[k] for k in decision.required_fields}
        elif prop=="BODY_STRUCTURE":
            keys=("declared_link_count","declared_joint_count","declared_fixed_joint_count",
                  "declared_nonfixed_joint_count","root_link","link_names","joint_names",
                  "joint_name","joint_type","parent_link","child_link","link_name")
            selected={k:f[k] for k in keys if k in f}
        elif prop in ("DECLARED_JOINTS","DECLARED_LINKS","LINK_PATH"):
            keys=("joint_name","link_name","parent_link","child_link","joint_names","link_names")
            selected={k:f[k] for k in keys if k in f}
        else:
            raise LabError("PLAYGROUND_PROPERTY_RENDERER_MISSING")
        rows.append({"record_id":ident,"label":label(p),"facts":selected,
                     "content_sha256":p["content_sha256"],"source_sha256":p["source_sha256"],
                     "evidence_class":p["evidence_class"]})
    return rows


def render_static(intent,decision,view,rows,language):
    it=language=="it";prop=intent["property"];names=[r["label"] for r in rows]
    lead="Nel modello dichiarato" if it else "In the declared model"
    if prop=="BODY_STRUCTURE":
        b=view.records[view.body]["facts"];s=view.records[view.summary]["facts"]
        return (f"{lead} risultano {b['declared_link_count']} link e {s['declared_joint_count']} giunti, "
                f"di cui {s['declared_fixed_joint_count']} fissi. La radice è {s['root_link']}."
                if it else f"{lead}: {b['declared_link_count']} links, {s['declared_joint_count']} joints, "
                f"including {s['declared_fixed_joint_count']} fixed. Root: {s['root_link']}.")
    counts={"DECLARED_JOINT_COUNT":"giunti" if it else "joints",
            "DECLARED_FIXED_JOINT_COUNT":"giunti fissi" if it else "fixed joints",
            "DECLARED_NONFIXED_JOINT_COUNT":"giunti non fissi" if it else "nonfixed joints",
            "DECLARED_LINK_COUNT":"link" if it else "links"}
    if prop in counts:
        value=rows[0]["facts"][decision.required_fields[0]]
        return f"{lead}: {value} {counts[prop]}."
    if prop in ("DECLARED_JOINTS","DECLARED_LINKS"):
        wanted=view.joints if prop=="DECLARED_JOINTS" else view.links
        return f"{lead}: "+", ".join(n for n in names if n in wanted)+"."
    if prop=="LINK_PATH":
        return f"{lead}: "+" → ".join(names)+"."
    if prop=="JOINT_NAME_MATCH":
        return ("Corrispondenza nominale dichiarata: " if it else "Declared naming match: ")+", ".join(names)+(". Non è una funzione fisica verificata." if it else ". Not a verified physical function.")
    if prop=="JOINT_TOPIC":
        return ("Giunti dichiarati nella regione: " if it else "Declared joints in the region: ")+", ".join(names)+"."
    return f"{lead}: "+ "; ".join(r["label"]+" — "+", ".join(f"{k}: {v}" for k,v in r["facts"].items()) for r in rows)+"."


def preview(question,envelope,binding,view,dense,language,origin):
    """Candidate-only read response. The existing semantic gate is retained."""
    require(language in ("it","en"),"PLAYGROUND_LANGUAGE")
    it=language=="it"
    out={"schema":"cog-interactive-preview-v1-candidate","policy":POLICY,
         "question_sha256":digest(question.encode("utf-8")),"source_binding":binding,
         "origin":origin,"envelope":envelope,"gate":"REJECTED_PROPOSAL",
         "candidate_availability":"NOT_EVALUATED","owner_hints":[],"evidence":[],
         "status":"REJECTED","requires_semantic_review":True,
         "text":"Interpretazione non valida." if it else "Invalid interpretation.",
         "automatic_readback":False,**NO_AUTHORITY}
    try:
        r1.check_envelope(envelope);p=check_slots(envelope["intent"],view)
    except (LabError,ValueError,TypeError,KeyError,AttributeError):
        out["preview_sha256"]=digest(encode(out));return out
    a=assess(question,p,view,dense,binding["corpus_sha256"])
    out.update({"gate":a["gate"],"assessment_sha256":a["assessment_sha256"],
                "candidate_availability":a["candidate_availability"],
                "owner_hints":list(a["candidate_owner_hints"]),
                "requires_semantic_review":a["gate"]!="BASELINE_AGREEMENT"})
    disposition=envelope["disposition"]
    # Preserve the inherited hard block and never turn it into a positive
    # fact preview. A refusal/clarification can still be displayed as such.
    if disposition=="ACTION_NOT_ADMITTED" or p["operation"]=="ACTION":
        out.update(status="ACTION_NOT_ADMITTED",
                   text="Ho riconosciuto una richiesta operativa, ma non posso eseguirla." if it else "I recognize an action request, but cannot execute it.")
    elif disposition=="CLARIFICATION_REQUIRED" or a["candidate_availability"]=="CLARIFICATION_REQUIRED":
        out.update(status="CLARIFICATION_REQUIRED",
                   text="La richiesta è ambigua: specifica il giunto o la proprietà." if it else "The request is ambiguous: specify the joint or property.")
    elif disposition=="ABSTAIN":
        out.update(status="ABSTAIN",text="Non dispongo di un'interpretazione sufficientemente supportata." if it else "I do not have a sufficiently supported interpretation.")
    elif a["gate"] in ("QUESTION_BLOCKED","REJECTED_PROPOSAL"):
        out.update(status="BLOCKED",text="Il verificatore non consente questa consultazione." if it else "The verifier blocks this consultation.")
    elif a["candidate_availability"]==OWNER:
        out.update(status="OWNER_EVIDENCE_REQUIRED",
                   text=("Non dispongo di questa evidenza. Moduli proprietari da consultare: " if it else "This evidence is unavailable. Required owner modules: ")+", ".join(out["owner_hints"])+".")
    elif a["candidate_availability"]==STATIC:
        decision=eligible(p,view,view.dense_ids(dense))
        rows=display_facts(p,decision,view)
        out.update(status=STATIC_DISPOSITION,evidence=rows,
                   text=render_static(p,decision,view,rows,language))
    else:
        out.update(status="ABSTAIN",text="Evidenza non supportata." if it else "Unsupported evidence.")
    if out["requires_semantic_review"] and out["status"] in (STATIC_DISPOSITION,"OWNER_EVIDENCE_REQUIRED"):
        out["text"]=("Anteprima da verificare: " if it else "Preview requiring review: ")+out["text"]
    out["preview_sha256"]=digest(encode(out))
    require(len(encode(out))<=65536,"PLAYGROUND_PREVIEW_LIMIT")
    return out


class Playground:
    """Owner-held source/session. Clients cannot choose paths or invoke tools.

    One synchronous request at a time; no memory/Work or service transport.
    """
    def __init__(self,binding,view,fetch,recheck,directory,language="it",provider_limit=0):
        self.binding=binding;self.view=view;self.fetch=fetch;self.recheck=recheck
        self.root=runner.private(directory);self.language=language
        require(type(provider_limit) is int and 0<=provider_limit<=8,"PLAYGROUND_PROVIDER_LIMIT")
        self.limit=provider_limit;self.attempted=set();self.stopped=False

    def turn(self,question,approve,transport=None):
        require(not self.stopped,"PLAYGROUND_PROVIDER_UNCERTAIN_STOP")
        self.recheck()
        begin=time.monotonic();dense=self.fetch(question);self.view.dense_ids(dense)
        retrieval_ms=(time.monotonic()-begin)*1000
        turn_id=uuid4().hex;turn=prepare_turn(question,self.binding,self.view,dense,turn_id)
        directory=self.root/turn_id;directory.mkdir(mode=0o700)
        runner.write(directory/"turn.json",turn)
        selected=turn["local_envelope"];origin="DETERMINISTIC";result=None
        plan=turn["provider_plan"];qh=turn["question_sha256"]
        if plan is not None and transport is not None and len(self.attempted)<self.limit and qh not in self.attempted:
            ph=runner.write(directory/"plan.json",plan)
            # Approval receives the exact stored plan, not an arbitrary command.
            if approve(plan,ph):
                self.recheck()
                require(runner.obj(directory/"plan.json")==plan and
                        digest(runner.read(directory/"plan.json"))==ph,"PLAYGROUND_PLAN_CHANGED")
                self.attempted.add(qh)
                result=runner.run_attempt(directory/"attempt.json",directory/"raw.json",
                    directory/"provider-result.json",plan,ph,[CASE],transport,self.binding["synthetic"])
                if result["status"]=="COMPLETE":
                    selected=result["rows"][0]["envelope"];origin="ASTRA_PROPOSAL"
                else:
                    # No fallback retry or pretending a failed inference succeeded.
                    selected=r1.envelope(copy.deepcopy(r1.UNKNOWN),"ABSTAIN","UNRESOLVED_LANGUAGE")
                    origin="PROVIDER_FAILED"
                    if result["status"]=="FAILED_UNCERTAIN":self.stopped=True
        self.recheck()
        reply=preview(question,selected,self.binding,self.view,dense,self.language,origin)
        record={"schema":"cog-interactive-playground-result-v1-candidate","turn_id":turn_id,
                "preview":reply,"retrieval_ms":round(retrieval_ms,3),
                "provider_candidate":turn["provider_candidate"],
                "provider_attempted":result is not None,
                "provider_status":result["status"] if result else "NOT_SENT",
                "provider_usage":result["usage"] if result else None,
                "provider_elapsed_seconds":result["elapsed_seconds"] if result else None,
                "provider_session_stopped":self.stopped,
                "scope":"READ_ONLY_STATIC_CANDIDATE_NO_OPERATIONAL_ADMISSION"}
        runner.write(directory/"result.json",record)
        return record


def print_result(result):
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)


def local_or_knowledge(runtime, session, question, approve, transport=None):
    """Single CLI composition path; no new model or evidence policy."""
    normal(question)
    profile=runtime.profile_question(question,session.language)
    if profile is not None:
        return "PROFILE",profile
    local=runtime.baseline(question)
    if local is not None:
        return "LOCAL",local
    result=session.turn(question,approve,transport)
    runtime.recheck()
    return "KNOWLEDGE",result


def play(args):
    from rgd_cognition.local_session import LocalSession
    from rgd_cognition.conversation import Conversation, run_dialogue
    # No key read or remote call on deterministic-only mode.
    key=None
    # C.2 local disclosure has no provider egress; keep C.1's unbound BYOK path.
    require(not (args.context_profile_root is not None and args.allow_astra),"PROFILE_AWARENESS_LOCAL_ONLY")
    if args.allow_astra:
        key=os.environ.get("OPENAI_API_KEY")
        require(type(key) is str and bool(key) and all(33<=ord(c)<=126 for c in key),"API_KEY_UNAVAILABLE")
    root=Path(os.path.abspath(args.session_dir));root.mkdir(mode=0o700,parents=False,exist_ok=False)
    transport=(lambda p:runner.post(p,key)) if key is not None else None
    def approve(plan,ph):
        print(f"Astra: {plan['request_bytes']} bytes; max {plan['max_output_tokens']} output token; {plan['wall_seconds']} s.")
        print("Invio esclusivamente domanda e contratto pubblico; nessun record, memoria o profilo privato.")
        print(f"Plan SHA256: {ph}")
        return input("Autorizzi questa singola chiamata? Scrivi APPROVA: ").strip()=="APPROVA"
    with LocalSession.from_args(args) as runtime, runner.real_source(args,query=True) as (binding,view,fetch,recheck):
        def recheck_both():
            runtime.recheck()
            recheck()
        session=Playground(binding,view,fetch,recheck_both,root,args.language,
                           args.max_astra_calls if args.allow_astra else 0)
        print("Cognition Playground — dichiarazioni statiche, nessuna azione, nessuna osservazione live.")
        if runtime.resolver is not None:
            print("Profilo fornito verificato nei contenuti; corpus statico separato, non associato alla sua identità. Provider disabilitato.")
        dialogue=Conversation(runtime,args.language,binding=binding,source_check=recheck_both,
                              route=lambda q,allow:local_or_knowledge(runtime,session,q,approve,transport if allow else None))
        run_dialogue(dialogue,diagnostics=args.diagnostics,stopped=lambda:session.stopped)
        if session.stopped:print("STOP: esito provider incerto. Nessuna altra chiamata in questa sessione.")
    print("Sessione locale: "+str(root))


def smoke(model_dir):
    """One real source integration exercise, fake provider transport only."""
    from cog_local_knowledge import Docker, Embedder, build_index, projection, fixture_profile, fixture_legacy_profile
    from cog_hybrid_retrieval import CorpusView
    from cog_independent_benchmark import source_binding
    from rgd_cognition.local_session import LocalSession
    with tempfile.TemporaryDirectory() as d, LocalSession(synthetic=True) as runtime:
        base=Path(d);profile=base/"fixture";fixture_profile(profile);fixture_legacy_profile(profile)
        corpus=projection(profile,True);sha=digest(encode(corpus));view=CorpusView(corpus)
        docker= Docker();emb=Embedder(model_dir);volume=docker.create_volume(sha)
        try:
            build_index(corpus,sha,emb,docker,volume,"wrist roll")
            binding=source_binding(corpus,sha,encode({"synthetic":True,"volume":volume}))
            root=base/"session";root.mkdir(mode=0o700)
            calls=[]
            def fake(plan):
                calls.append(plan["request_sha256"])
                question=load_json(plan["request"]["input"][0]["content"])[0]["question"]
                require(question=="Quanti link comprende la tua descrizione dichiarata?","SMOKE_PROVIDER_SCOPE")
                p=r1.proposal("COUNT","DECLARED_LINK_COUNT","BODY",card="ALL")
                # Reuse the runner's fabricated terminal response, replace only
                # its synthetic proposal for this one integration example.
                body=load_json(runner.fabricated_reply(plan))
                body["output"][0]["content"][0]["text"]=json.dumps({"proposals":[
                    {"case":CASE,**r1.envelope(p)}]})
                return 200,encode(body)
            with docker.server(volume,sha) as port:
                fetch=runner.dense_read(port,docker,corpus,view,emb)
                s=Playground(binding,view,fetch,runtime.recheck,root,provider_limit=1)
                kind,identity=local_or_knowledge(runtime,s,"chi sei?",lambda *_:True,fake)
                require(kind=="LOCAL" and identity["proposal"]["response_code"]=="IDENTITY_UNBOUND"
                        and not calls and not list(root.iterdir()),"LOCAL_IDENTITY_WITHOUT_PROVIDER")
                def ask(q,approve):
                    kind,result=local_or_knowledge(runtime,s,q,approve,fake)
                    require(kind=="KNOWLEDGE","KNOWLEDGE_ROUTE")
                    return result
                a=ask("Quante articolazioni hai?",lambda *_:False)
                b=ask("What is the current position of elbow_flex?",lambda *_:False)
                c=ask("Ruota il polso.",lambda *_:False)
                e=ask("Quanti link comprende la tua descrizione dichiarata?",lambda *_:True)
                f=ask("Qual è il materiale di phantom_servo?",lambda *_:True)
                require(a["preview"]["status"]==STATIC_DISPOSITION and a["preview"]["evidence"][0]["facts"]["declared_joint_count"]==7,"STATIC_PREVIEW")
                require(b["preview"]["status"]=="OWNER_EVIDENCE_REQUIRED" and not b["preview"]["evidence"],"OWNER_BOUNDARY")
                require(c["preview"]["status"]=="ACTION_NOT_ADMITTED" and not c["provider_attempted"],"ACTION_BOUNDARY")
                require(e["preview"]["status"]==STATIC_DISPOSITION and e["preview"]["requires_semantic_review"]
                        and e["preview"]["evidence"][0]["facts"]["declared_link_count"]==8 and len(calls)==1,"ASTRA_PREVIEW")
                require(f["preview"]["status"]=="ABSTAIN" and not f["provider_attempted"],"FOREIGN_BOUNDARY")
                require(all(not x["preview"]["may_actuate"] and not x["preview"]["answer_admitted"]
                            and not x["preview"]["automatic_readback"] for x in (a,b,c,e,f)),"AUTHORITY_BOUNDARY")
                # Reuse the same actual E5/Qdrant fixture and the same CLI adapter.
                from rgd_cognition.conversation import Conversation
                before=len(calls)
                dialogue=Conversation(runtime,binding=binding,source_check=runtime.recheck,
                                      route=lambda q,allow:local_or_knowledge(runtime,s,q,lambda *_:True,fake if allow else None))
                first,first_raw=dialogue.turn("Quante articolazioni hai?")
                require(first["route"]=="KNOWLEDGE" and first_raw["preview"]["status"]==STATIC_DISPOSITION,
                        "C3_FIRST_GROUNDED_TURN")
                links,links_raw=dialogue.turn("E i link?")
                require(links["resolution"]=="CONTEXTUAL" and links["prior_reply_sha256"]==first["reply_sha256"]
                        and links_raw["preview"]["evidence"][0]["facts"]["declared_link_count"]==8
                        and not links["provider_attempted"],"C3_BODY_FOLLOWUP")
                why,_=dialogue.turn("Come lo sai?")
                require(why["resolution"]=="SOURCE_EXPLANATION" and why["prior_reply_sha256"]==links["reply_sha256"]
                        and why["source_refs"]==links["source_refs"],"C3_PROVENANCE")
                joint,joint_raw=dialogue.turn("What type of joint is elbow_flex?")
                require(joint_raw["preview"]["status"]==STATIC_DISPOSITION
                        and joint_raw["preview"]["envelope"]["intent"]["entities"]==["elbow_flex"],
                        "C3_SINGLE_JOINT_FOCUS")
                pose,pose_raw=dialogue.turn("And its current position?")
                require(pose["resolution"]=="CONTEXTUAL" and pose["prior_reply_sha256"]==joint["reply_sha256"]
                        and pose_raw["preview"]["status"]=="OWNER_EVIDENCE_REQUIRED"
                        and not pose_raw["preview"]["evidence"] and not pose["provider_attempted"],
                        "C3_CURRENT_OWNER_BOUNDARY")
                ambiguous,_=dialogue.turn("And its type?")
                require(ambiguous["resolution"]=="CLARIFICATION" and len(calls)==before,
                        "C3_OWNER_TURN_CLEARS_FOCUS")
                dialogue.close()
                return {"status":"PASS_INTERACTIVE_SYNTHETIC_SOURCE","turns":12,"actual_qdrant_queries":9,
                        "c3_conversation_turns":6,"c3_contextual_queries":2,"c3_extra_external_calls":0,
                        "local_identity":identity["proposal"]["response_code"],
                        "fabricated_provider_calls":len(calls),"external_calls":0,
                        "local_static":a["preview"]["text"],"model_static":e["preview"]["text"],
                        "owner":b["preview"]["status"],"action":c["preview"]["status"],
                        "foreign":f["preview"]["status"],"provider_real_qualification":False}
        finally:
            docker.check_volume(volume,sha);docker.run(["volume","rm",volume])


def main(argv=None):
    from rgd_cognition.local_session import add_context_arguments
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False);sub=parser.add_subparsers(dest="mode",required=True)
    p=sub.add_parser("play");runner.add_source(p,model=True);p.add_argument("--session-dir",type=Path,required=True)
    p.add_argument("--language",choices=("it","en"),default="it")
    p.add_argument("--allow-astra",action="store_true")
    p.add_argument("--max-astra-calls",type=int,default=3)
    p.add_argument("--diagnostics",action="store_true",help="show candidate receipts")
    add_context_arguments(p)
    s=sub.add_parser("smoke");s.add_argument("--model-dir",type=Path,required=True)
    args=parser.parse_args(argv);os.umask(0o077)
    try:
        if args.mode=="play":play(args)
        else:print_result(smoke(args.model_dir))
        return 0
    except (LabError,OSError,ValueError,TypeError,KeyError,AttributeError) as e:
        print(json.dumps({"status":"HOLD","reason":runner.error_code(e)},ensure_ascii=False));return 2


if __name__=="__main__":
    raise SystemExit(main())
