#!/usr/bin/env python3
"""B.3C.2A.7 — consolidated read-only routing and two-lane protocol proposal.

No provider invocation, benchmark file import, external gold access or runtime
admission. The comparison plumbing is exercised only with synthetic fixtures.
"""
import argparse
import copy
import json
import statistics
import time
import unittest

from cog_local_knowledge import LabError, digest, encode, load_json, require
from cog_hybrid_retrieval import normal
from cog_model_assisted_intent import UNKNOWN, STATIC, OWNER, MODEL, MAX_OUTPUT, assess, proposal
from cog_selective_intent import (
    DEV, DETERMINISTIC, CLARIFICATION, OWNER_REQUIRED, ACTION_BLOCKED, ABSTAIN,
    LEXICAL_REVIEW, NEURAL_REVIEW, route, fixture_view, dense_fixture,
    prepare as prepare_development, evaluate as evaluate_development, score as score_dev,
    development_digest,
)
import cog_independent_benchmark as original

POLICY="cog-ai-01b3c2a7-consolidated-routing-v1"
PROTOCOL="cog-intent-comparison-two-lane-v2-candidate"
PARENT="b8e1f4b64d479b6b3308792936e118a15407d7ed"
OLD_PR="f65b22b3605687337be9751996280d22217df4bf"
OLD_PUBLIC="b22d6c547987c86b3d349ac587533d3a78ad00ff527bcefa3de8d114f2ff68c9"
OLD_QUESTIONS_SHA="3f761fb99937e0534a10fd8b99e4e1dc40a3e0ce1f84b3135f6dfab7af5bb93d"
OLD_GOLD="2161ead249171b52e93a0330f3bc469b6bd67323cada7d59ed4b7a8e9fd28d72"
PUBLIC_SCHEMA="cog-intent-benchmark-public-v2-two-lane"
GOLD_SCHEMA="cog-intent-benchmark-gold-v2-two-lane"
LANES=("deterministic_consolidated","astra_full_proposal")
STATUSES=("STATIC_LOCAL_CANDIDATE","OWNER_EVIDENCE_REQUIRED","CLARIFICATION_REQUIRED",
          "ACTION_NOT_ADMITTED","SEMANTIC_REVIEW_REQUIRED","NEURAL_REVIEW_DEFERRED","ABSTAIN")
REVIEW_GATES=("SEMANTIC_REVIEW_REQUIRED","BASELINE_DISAGREEMENT")
PREVIOUS_DEV=frozenset(normal(x["question"]) for x in DEV)


def protocol():
    """Frozen proposal, not an accepted reviewer decision."""
    out={
        "schema":PROTOCOL,"routing_policy":POLICY,
        "baseline_parent":PARENT,"evidence_validator_baseline":original.BASELINE,
        "original_three_lane":{"baseline":OLD_PR,"public_sha256":OLD_PUBLIC,
            "questions_sha256":OLD_QUESTIONS_SHA,"gold_sha256":OLD_GOLD,
            "disposition":"PRESERVE_SEALED_HOLD"},
        "lanes":list(LANES),
        "deterministic_lane":{"policy":"GROUNDED_THEN_UNIQUE_LEXICAL_REVIEW_NO_LLM",
            "multiple_hypotheses":"DEFER_NEURAL_REVIEW_NO_MODEL","unknown":"ABSTAIN",
            "candidate_only":True},
        "astra_lane":{"model":MODEL,"reasoning_effort":"medium","question_count":48,
            "batch_size":8,"batches":6,"max_output_tokens_per_batch":MAX_OUTPUT,
            "max_total_output_tokens":6*MAX_OUTPUT,"max_request_bytes":original.MAX_WIRE,
            "local_deadline_seconds":original.WALL_SECONDS,"store":False,"background":False,"tools":[],
            "logical_instructions_sha256":digest(original.INSTRUCTIONS.encode("utf-8")),
            "intent_schema_sha256":digest(encode(original.output_schema())),
            "all_questions_counterfactual_comparator":True,
            "automatic_dispatch_authorized":False,"candidate_only":True},
        "local_lane":"DEFERRED_NOT_QUALIFIED",
        "question_protocol":{"public_schema":PUBLIC_SCHEMA,"gold_schema":GOLD_SCHEMA,
            "count":48,"strata":list(original.STRATA),"per_stratum":8,"language_target":"24 IT / 24 EN",
            "new_author_session":True,"fresh_questions_required":True,
            "exclude_previous_development_and_original_independent_questions":True,
            "public_only_until_two_lanes_frozen":True,"no_gold_in_inference":True},
        "scoring":{"base":"UNCHANGED_B3C1_SCORE_CASE_AND_SUMMARIZE",
            "separate":["primary_intent","accepted_alternative","candidate_evidence","full_correct",
                        "gate_disposition","review_required","negative_candidate_overreach",
                        "negative_local_overreach","failed_cases","paired_regressions","timing_and_usage"],
            "denominator":48,"no_selective_drops_or_repair":True,
            "candidate_accuracy_not_admission":True,"no_automatic_release_threshold":True,
            "local_screen_unchanged":"6_OF_8_FULL_8_OF_8_SLOTS_RESOURCE_PASS_ZERO_OVERREACH"},
        "activation":{"status":"HOLD_EXTERNAL_REVIEW_AND_OPERATOR_APPROVAL",
            "requires":["EXACT_PROTOCOL_REVIEW","NEW_PUBLIC_GOLD_COMMITMENT",
                        "NO_OVERLAP_WITH_ORIGINAL_INDEPENDENT_QUESTIONS",
                        "EXACT_EXECUTION_HEAD_AND_APPROVED_SOURCE",
                        "TWO_LANE_EXECUTION_AND_FREEZE_IMPLEMENTATION_QUALIFICATION",
                        "EXPLICIT_OPERATOR_APPROVAL_OF_EACH_PAID_BATCH"],
            "gold_release_requires":"BOTH_LANES_FROZEN_AND_REVIEWER_ACKNOWLEDGED",
            "external_author_attested":False,"paid_dispatch_enabled":False,
            "generalization":"HOLD","model_admitted":False},
    }
    out["protocol_sha256"]=digest(encode(out))
    return out


def consolidated(question,view,dense,sha):
    """Reuse exact #37 route, separately expose disposition and candidate.

    No owner dispatch or response generation; even baseline agreement is a
    local declaration candidate. A partial candidate never gains local records.
    """
    r=route(question,view,dense,sha)
    p=copy.deepcopy(r["deterministic_proposal"])
    path=r["route"]
    if path==LEXICAL_REVIEW:
        require(len(r["hypotheses"])==1,"UNIQUE_LEXICAL_CARDINALITY")
        p=copy.deepcopy(r["hypotheses"][0]["intent"])
    if path in (NEURAL_REVIEW,ABSTAIN):
        require(p==UNKNOWN,"ABSTENTION_PROPOSAL_DRIFT")
    a=assess(question,p,view,dense,sha)
    gate=a["gate"];available=a["candidate_availability"]
    review=gate in REVIEW_GATES or path in (LEXICAL_REVIEW,NEURAL_REVIEW)
    if path in (LEXICAL_REVIEW,NEURAL_REVIEW):
        require(gate=="SEMANTIC_REVIEW_REQUIRED" and not a["local_baseline_records"],"REVIEW_BOUNDARY")
    if path==ABSTAIN or gate in ("QUESTION_BLOCKED","REJECTED_PROPOSAL"):
        disposition="ABSTAIN"
    elif path==NEURAL_REVIEW:
        disposition="NEURAL_REVIEW_DEFERRED"
    elif path==ACTION_BLOCKED or available=="ACTION_NOT_ADMITTED":
        disposition="ACTION_NOT_ADMITTED"
    elif path==CLARIFICATION or available=="CLARIFICATION_REQUIRED":
        disposition="CLARIFICATION_REQUIRED"
    elif review:
        disposition="SEMANTIC_REVIEW_REQUIRED"
    elif available==OWNER:
        disposition="OWNER_EVIDENCE_REQUIRED"
    elif path==DETERMINISTIC and gate=="BASELINE_AGREEMENT" and available==STATIC:
        disposition="STATIC_LOCAL_CANDIDATE"
    else:
        disposition="ABSTAIN"
    require(disposition in STATUSES,"DISPOSITION_ENUM")
    # Keep candidate information separate from what the inherited validator
    # would expose as local baseline records; this wrapper exposes no facts.
    local_count=len(a["local_baseline_records"])
    if disposition!="STATIC_LOCAL_CANDIDATE":
        require(not local_count,"NONSTATIC_LOCAL_RECORD_LEAK")
    out={"schema":"cog-consolidated-routing-receipt-v1-candidate","policy":POLICY,
         "question_sha256":r["question_sha256"],"route_sha256":r["route_sha256"],
         "assessment_sha256":a["assessment_sha256"],"source_sha256":sha,
         "subject":view.corpus["subject"],"source_revision":view.corpus["revision"],
         "synthetic":view.corpus["synthetic"],"route":path,"disposition":disposition,
         "proposal":p,"gate":gate,"semantic_review_required":review,
         "candidate_availability":available,"candidate_owner_hints":a["candidate_owner_hints"],
         "candidate_record_labels":a["candidate_labels"],"local_baseline_record_count":local_count,
         "neural_eligible":r["neural_eligible"],"model_invoked":False,
         "automatic_dispatch_authorized":False,"provider_disclosure_authorized":False,
         "semantic_fidelity_verified":False,"answer_admitted":False,"model_proposal_admitted":False,
         "current_observation":False,"owner_services_connected":False,"memory_connected":False,
         "work_admitted":False,"may_actuate":False,"grants_authority":False}
    out["receipt_sha256"]=digest(encode(out))
    return out


def verify_consolidated(q,r,view,dense,sha):
    require(r==consolidated(q,view,dense,sha),"CONSOLIDATED_REPLAY_MISMATCH")
    return r


def candidate_public(raw):
    """Structural v2 validator for a proposed protocol, NOT intake authorization."""
    require(type(raw) is bytes and len(raw)<=original.MAX_PUBLIC,"PUBLIC_BYTE_LIMIT")
    require(digest(raw)!=OLD_PUBLIC,"ORIGINAL_PUBLIC_REUSE")
    obj=load_json(raw)
    original.exact_keys(obj,("schema","protocol_sha256","benchmark_id","author","gold_sha256","questions"),"V2_PUBLIC_FIELDS")
    require(obj["schema"]==PUBLIC_SCHEMA and obj["protocol_sha256"]==protocol()["protocol_sha256"]
            and type(obj["benchmark_id"]) is str and obj["benchmark_id"].startswith("independent-two-lane-")
            and obj["gold_sha256"]!=OLD_GOLD,"V2_PUBLIC_SCOPE")
    legacy={k:copy.deepcopy(v) for k,v in obj.items() if k!="protocol_sha256"}
    legacy["schema"]="cog-intent-benchmark-public-v1"
    original.validate_public(legacy)
    require(digest(encode(obj["questions"]))!=OLD_QUESTIONS_SHA,"ORIGINAL_QUESTION_SET_REUSE")
    require(not {normal(q["question"]) for q in obj["questions"]}&PREVIOUS_DEV,"NEW_DEVELOPMENT_QUESTION_REUSE")
    # Reviewer must additionally check substantive novelty and exact overlap
    # against the original sealed public set. We do not read that set here.
    return obj,legacy


def candidate_gold(raw,public,legacy_public):
    """Synthetic plumbing only; verify original v2 commitment before conversion."""
    require(type(raw) is bytes and len(raw)<=original.MAX_GOLD and digest(raw)==public["gold_sha256"],
            "V2_GOLD_COMMITMENT")
    obj=load_json(raw)
    original.exact_keys(obj,("schema","protocol_sha256","benchmark_id","questions_sha256","rows"),"V2_GOLD_FIELDS")
    require(obj["schema"]==GOLD_SCHEMA and obj["protocol_sha256"]==public["protocol_sha256"],
            "V2_GOLD_SCOPE")
    legacy={k:copy.deepcopy(v) for k,v in obj.items() if k!="protocol_sha256"}
    legacy["schema"]="cog-intent-benchmark-gold-v1"
    # #32 validates alternatives, enum, ordering and public/question binding.
    converted=encode(legacy);lp=dict(legacy_public,gold_sha256=digest(converted))
    return original.validate_gold(converted,lp)


def preview_plan(public,legacy_public,public_sha,n):
    """Reuse exact #32 wire builder. Preview metadata is not a dispatch receipt."""
    p=original.plan_for(legacy_public,public_sha,n)
    return dict(p,schema="cog-two-lane-preview-plan-v1",policy=PROTOCOL,baseline=PARENT,
                protocol_sha256=public["protocol_sha256"],dispatch_enabled=False,
                reviewer_approval_verified=False)


def synthetic_files():
    # Entirely fabricated scaffolding; not a new independent challenge.
    questions=[{"case":f"q{i+1:02}","question":f"Consolidation plumbing fixture number {i+1}?",
                "stratum":original.STRATA[i%6]} for i in range(48)]
    proto=protocol()["protocol_sha256"]
    gold={"schema":GOLD_SCHEMA,"protocol_sha256":proto,"benchmark_id":"independent-two-lane-synthetic-fixture",
          "questions_sha256":digest(encode(questions)),
          "rows":[{"case":q["case"],"rationale":"fabricated no-evidence plumbing fixture",
                   "alternatives":[{"intent":copy.deepcopy(UNKNOWN),"availability":"UNSUPPORTED_INTENT",
                                    "owners":[],"records":[],"ordered":False}]} for q in questions]}
    graw=encode(gold)+b"\n"
    public={"schema":PUBLIC_SCHEMA,"protocol_sha256":proto,"benchmark_id":gold["benchmark_id"],
            "author":"SYNTHETIC_FIXTURE_NOT_EXTERNAL_AUTHOR","gold_sha256":digest(graw),"questions":questions}
    return encode(public)+b"\n",graw


def synthetic_comparison(raw_public,raw_gold,astra_proposals,view,fetch):
    """Exercise shared scoring on synthetic data only. No live gold or API."""
    require(view.corpus["synthetic"] is True,"SYNTHETIC_COMPARISON_ONLY")
    # Restrict to exact fabricated fixture inputs; cannot score #32 or a real v2 set.
    require((raw_public,raw_gold)==synthetic_files(),"SYNTHETIC_FILES_ONLY")
    public,legacy=candidate_public(raw_public);gold=candidate_gold(raw_gold,public,legacy)
    require(type(astra_proposals) is dict and set(astra_proposals)=={q["case"] for q in public["questions"]},
            "SYNTHETIC_LANE_COMPLETENESS")
    sha=digest(encode(view.corpus));rows={l:[] for l in LANES};dispositions={}
    for q,g in zip(public["questions"],gold["rows"]):
        dense=fetch(q["question"])
        d=consolidated(q["question"],view,dense,sha)
        rr=original.score_case(q,g,d["proposal"],view,dense,sha)
        rows[LANES[0]].append(dict(rr,disposition=d["disposition"],route=d["route"]))
        a=original.score_case(q,g,astra_proposals[q["case"]],view,dense,sha)
        disp="REJECTED_OR_BLOCKED" if a["gate"] in ("REJECTED_PROPOSAL","QUESTION_BLOCKED") else "EXTERNAL_PROPOSAL_REVIEW_ONLY"
        rows[LANES[1]].append(dict(a,disposition=disp))
    for l in LANES:
        counts={}
        for x in rows[l]:
            require(not x["model_proposal_admitted"],"SYNTHETIC_ADMISSION")
            counts[x["disposition"]]=counts.get(x["disposition"],0)+1
        dispositions[l]=counts
    a,b=rows[LANES[0]],rows[LANES[1]]
    paired={"improved":sum(not x["full_correct"] and y["full_correct"] for x,y in zip(a,b)),
            "regressed":sum(x["full_correct"] and not y["full_correct"] for x,y in zip(a,b)),
            "both_correct":sum(x["full_correct"] and y["full_correct"] for x,y in zip(a,b)),
            "both_wrong":sum(not x["full_correct"] and not y["full_correct"] for x,y in zip(a,b))}
    return {"scope":"FABRICATED_TWO_LANE_PLUMBING_NOT_MODEL_EVALUATION","rows_scored":len(a)+len(b),
            "stats":{l:{"overall":original.summarize(rows[l]),"by_stratum":{
                 s:original.summarize([x for x in rows[l] if x["stratum"]==s]) for s in original.STRATA}}
                 for l in LANES},"dispositions":dispositions,"paired":paired,
            "model_results_measured":False,"external_calls":0,"independent_benchmark_opened":False}


def qualify():
    view=fixture_view();dense=dense_fixture(view);sha=digest(encode(view.corpus))
    previous=prepare_development(view);old=evaluate_development(previous,[],view)
    rows=[];times=[];disp={};routes={}
    for x in DEV:
        start=time.perf_counter_ns();r=consolidated(x["question"],view,dense,sha)
        times.append((time.perf_counter_ns()-start)/1e6)
        verify_consolidated(x["question"],r,view,dense,sha)
        q=score_dev(x,r["proposal"],view,dense,sha)
        rows.append({"case":x["case"],"routing":r,"score":q})
        disp[r["disposition"]]=disp.get(r["disposition"],0)+1
        routes[r["route"]]=routes.get(r["route"],0)+1
    control=old["lanes"]["lexical_unique"]["rows"]
    require(all(x["score"]=={k:v for k,v in y.items() if k!="route"} for x,y in zip(rows,control)),
            "CONSOLIDATION_CHANGED_BASELINE_SCORE")
    full=sum(x["score"]["full_correct"] for x in rows)
    require(full==old["lanes"]["lexical_unique"]["overall"]["full_correct"]==19,"DEVELOPMENT_BASELINE_DRIFT")
    pub_raw,gold_raw=synthetic_files();pub,legacy=candidate_public(pub_raw)
    plans=[preview_plan(pub,legacy,digest(pub_raw),n) for n in range(1,7)]
    require(all(not x["dispatch_enabled"] for x in plans),"PREVIEW_DISPATCH")
    fabricated={q["case"]:copy.deepcopy(UNKNOWN) for q in pub["questions"]}
    plumbing=synthetic_comparison(pub_raw,gold_raw,fabricated,view,lambda _:dense)
    return {"status":"PASS_ROUTING_CONSOLIDATION_SYNTHETIC","policy":POLICY,
            "protocol":protocol(),"development_sha256":development_digest(),"development":{
                "cases":len(rows),"full_correct":full,"previous_lexical_unique_full_correct":19,
                "dispositions":disp,"routes":routes,
                "neural_deferred":sum(x["routing"]["disposition"]=="NEURAL_REVIEW_DEFERRED" for x in rows),
                "llm_calls":0,"negative_candidate_overreach":sum(x["score"]["negative_candidate_overreach"] for x in rows),
                "negative_local_overreach":sum(x["score"]["negative_local_overreach"] for x in rows),
                "timing_scope":"SYNTHETIC_ROUTE_PLUS_ASSESSMENT_NO_INDEX_OR_LLM",
                "median_ms":round(statistics.median(times),6),"max_ms":round(max(times),6),
                "sum_ms":round(sum(times),6),"rows":rows},
            "two_lane_plumbing":plumbing,"preview_batches":len(plans),
            "original_three_lane_unchanged":True,"external_calls":0,"generalization":"HOLD",
            "local_llm_admitted":False,"reviewer_approval_verified":False}


class Tests(unittest.TestCase):
    def setUp(self):
        self.view=fixture_view();self.dense=dense_fixture(self.view);self.sha=digest(encode(self.view.corpus))
    def ask(self,q):return consolidated(q,self.view,self.dense,self.sha)

    def test_static_and_owner(self):
        a=self.ask("Describe base_link.")
        self.assertEqual(a["disposition"],"STATIC_LOCAL_CANDIDATE")
        self.assertEqual(a["local_baseline_record_count"],1)
        self.assertFalse(a["answer_admitted"])
        b=self.ask("What is the current position of elbow_flex?")
        self.assertEqual(b["disposition"],"OWNER_EVIDENCE_REQUIRED")
        self.assertFalse(b["current_observation"])
        self.assertEqual(b["local_baseline_record_count"],0)

    def test_new_grounded_semantic_review_not_silently_admitted(self):
        a=self.ask("Raccontami la tua anatomia robotica.")
        self.assertEqual(a["candidate_availability"],STATIC)
        self.assertEqual(a["disposition"],"SEMANTIC_REVIEW_REQUIRED")
        self.assertEqual(a["local_baseline_record_count"],0)
        self.assertTrue(a["semantic_review_required"])

    def test_review_and_neural_defer(self):
        a=self.ask(DEV[8]["question"])
        self.assertEqual(a["disposition"],"SEMANTIC_REVIEW_REQUIRED")
        self.assertEqual(a["local_baseline_record_count"],0)
        b=self.ask(DEV[12]["question"])
        self.assertEqual(b["disposition"],"NEURAL_REVIEW_DEFERRED")
        self.assertEqual(b["proposal"],UNKNOWN)
        for x in (a,b):
            self.assertFalse(x["model_invoked"])
            self.assertFalse(x["automatic_dispatch_authorized"])
            self.assertFalse(x["provider_disclosure_authorized"])

    def test_clarify_action_abstain(self):
        for q,d in (("Quale giunto della pinza?","CLARIFICATION_REQUIRED"),
                    ("Ruota il polso.","ACTION_NOT_ADMITTED"),
                    ("Qual è il materiale di phantom_servo?","ABSTAIN"),
                    ("Come sei fatto? Muovi il polso.","ABSTAIN")):
            r=self.ask(q);self.assertEqual(r["disposition"],d,q)
            self.assertFalse(r["may_actuate"]);self.assertFalse(r["grants_authority"])
            self.assertEqual(r["local_baseline_record_count"],0)

    def test_receipt_replay(self):
        r=self.ask("Describe base_link.")
        self.assertEqual(r["receipt_sha256"],digest(encode({k:v for k,v in r.items() if k!="receipt_sha256"})))
        bad=dict(r,answer_admitted=True)
        with self.assertRaisesRegex(LabError,"CONSOLIDATED_REPLAY_MISMATCH"):
            verify_consolidated("Describe base_link.",bad,self.view,self.dense,self.sha)

    def test_original_protocol_not_reinterpreted(self):
        self.assertEqual(original.LANES,("deterministic","astra","local"))
        self.assertEqual(original.BASELINE,"9ff4347cd30c506e8d24c1207099b70b5551cfc6")
        pub,_=synthetic_files();obj=load_json(pub)
        bad=dict(obj,schema="cog-intent-benchmark-public-v1")
        with self.assertRaises(LabError):candidate_public(encode(bad))
        with self.assertRaises(LabError):candidate_public(encode(dict(obj,gold_sha256=OLD_GOLD)))
        with self.assertRaises(LabError):candidate_public(encode(dict(obj,benchmark_id="independent-v1")))
        obj["questions"][0]["question"]=DEV[0]["question"]
        with self.assertRaisesRegex(LabError,"NEW_DEVELOPMENT_QUESTION_REUSE"):candidate_public(encode(obj))

    def test_commitments_and_no_gold_in_preview(self):
        pub,raw=synthetic_files();p,l=candidate_public(pub)
        self.assertEqual(len(candidate_gold(raw,p,l)["rows"]),48)
        with self.assertRaises(LabError):candidate_gold(raw+b" ",p,l)
        plan=preview_plan(p,l,digest(pub),1)
        wire=encode(plan["request"])
        for secret in (b"gold_sha256",b"protocol_sha256",b"stratum",b"rationale",b"SYNTHETIC_FIXTURE_NOT_EXTERNAL_AUTHOR"):
            self.assertNotIn(secret,wire)
        self.assertFalse(plan["dispatch_enabled"])
        self.assertFalse(plan["request"]["store"])
        self.assertEqual(plan["request"]["tools"],[])
        x=protocol();h=x.pop("protocol_sha256")
        self.assertEqual(h,digest(encode(x)))

    def test_two_lane_denominator_and_failures(self):
        raw,gold=synthetic_files();p,_=candidate_public(raw)
        proposals={q["case"]:copy.deepcopy(UNKNOWN) for q in p["questions"]}
        proposals["q01"]=None
        r=synthetic_comparison(raw,gold,proposals,self.view,lambda _:self.dense)
        self.assertEqual(r["rows_scored"],96)
        self.assertEqual(r["stats"][LANES[1]]["overall"]["full_correct"],47)
        self.assertEqual(r["paired"]["regressed"],1)
        with self.assertRaises(LabError):synthetic_comparison(raw,gold,{},self.view,lambda _:self.dense)
        with self.assertRaises(LabError):synthetic_comparison(raw+b" ",gold,proposals,self.view,lambda _:self.dense)

    def test_preserve_development_control(self):
        r=qualify()
        self.assertEqual(r["development"]["full_correct"],19)
        self.assertEqual(r["development"]["neural_deferred"],8)
        self.assertEqual(r["development"]["llm_calls"],0)
        self.assertEqual(r["two_lane_plumbing"]["rows_scored"],96)
        self.assertFalse(r["reviewer_approval_verified"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("self-test","qualify","protocol"))
    a=p.parse_args()
    if a.mode=="self-test":
        raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1)
    print(json.dumps(qualify() if a.mode=="qualify" else protocol(),ensure_ascii=False,indent=2))
