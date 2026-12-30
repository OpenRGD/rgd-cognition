#!/usr/bin/env python3
"""Development-only deterministic-first routing and selective semantic hypotheses.

No inference, owner connection, private corpus, gold import, or authority here.
Whole constructions, partial lexical hypotheses and semantic review are distinct.
"""
import argparse
import copy
import re
import statistics
import time
import unicodedata
import unittest

from cog_local_knowledge import LabError, digest, encode, require
from cog_hybrid_retrieval import normal
from cog_semantic_composer import bounded_frame, mentions, fixture_view, reduced_valid, reduce_intent
from cog_model_assisted_intent import (
    UNKNOWN, proposal, parse_shape, check_slots, assess, STATIC, OWNER, CORE, RI, PROP, CAL,
)
from cog_local_intent_runner import ESCALATION_QUESTIONS

POLICY="cog-ai-01b3c2a6-routing-v1"
DETERMINISTIC="DETERMINISTIC"
CLARIFICATION="CLARIFICATION_REQUIRED"
OWNER_REQUIRED="DETERMINISTIC_OWNER_REQUIRED"
ACTION_BLOCKED="ACTION_NOT_ADMITTED"
ABSTAIN="ABSTAIN"
LEXICAL_REVIEW="LEXICAL_REVIEW_REQUIRED"
NEURAL_REVIEW="NEURAL_REVIEW_ELIGIBLE"
PRE_REGISTERED_COUNTS={DETERMINISTIC:6,CLARIFICATION:1,OWNER_REQUIRED:1,
                       LEXICAL_REVIEW:4,NEURAL_REVIEW:8,ABSTAIN:8}
# No generic corpus lookup. Only this narrow partial-lexical diagnostic vocabulary.
# Contextual property mentions can compete; they are hypotheses, NOT semantic proofs.
PROPERTY_WORDS={
    "type":"JOINT_TYPE","tipo":"JOINT_TYPE","topology":"TOPOLOGY","topologia":"TOPOLOGY",
    "parent":"PARENT_LINK","padre":"PARENT_LINK","child":"CHILD_LINK","figlio":"CHILD_LINK",
    "material":"MATERIAL","materiale":"MATERIAL","mass":"MASS","massa":"MASS","peso":"MASS",
    "color":"COLOR","colour":"COLOR","colore":"COLOR",
    "position":"JOINT_POSITION","posizione":"JOINT_POSITION","angle":"JOINT_POSITION","angolo":"JOINT_POSITION",
    "calibration":"CALIBRATION","calibrazione":"CALIBRATION",
}
DECLARED_WORDS={"declared","dichiarato","dichiarata","dichiarati","dichiarate"}
CURRENT_WORDS={"current","attuale","now","ora","adesso"}
# Function words and request framing only. Unknown qualifiers, temporal references,
# conjunctions, commands, negation, and additional clauses are not dropped.
FRAME_WORDS=set(("please specify identify tell me the of for from in within what is its i need "
                 "reading joint link mi interessa il la di del della per vorrei i dati nella "
                 "nel serve giunto articolazione a da un una sul sulla").split())
TOKEN=re.compile(r"\b\w+\b",re.UNICODE)


def word(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c))


def partial_hypotheses(question,view):
    """Generate bounded candidates from independent *local* span witnesses.

    Co-occurrence does not establish syntactic attachment. Even a single
    hypothesis is review-only; multiple hypotheses never auto-select.
    """
    def reject(reason):
        return {"status":"NO_PARTIAL_WITNESS","reason":reason,"hypotheses":[]}
    if not re.fullmatch(r"[\w ]+[?.]?",question,re.UNICODE):
        return reject("SURFACE_NOT_ADMITTED")
    found=mentions(question,view)
    exact=[m for m in found if m["basis"]=="EXACT_DECLARED_IDENTIFIER"]
    if len(exact)!=1 or any((m["start"],m["end"])!=(exact[0]["start"],exact[0]["end"]) for m in found):
        return reject("SINGLE_EXPLICIT_COMPONENT_REQUIRED")
    entity=exact[0]
    anchors=[];declared=[];current=[]
    for m in TOKEN.finditer(question):
        if (m.start(),m.end())==(entity["start"],entity["end"]):
            continue
        token=word(m.group())
        witness={"start":m.start(),"end":m.end(),"text":m.group(),"normalized":token}
        if token in PROPERTY_WORDS:
            anchors.append(dict(witness,property=PROPERTY_WORDS[token]))
        elif token in DECLARED_WORDS:
            declared.append(witness)
        elif token in CURRENT_WORDS:
            current.append(witness)
        elif token not in FRAME_WORDS:
            return reject("UNACCOUNTED_WORD_OR_QUALIFIER")
    if not anchors or len({a["property"] for a in anchors})!=len(anchors):
        return reject("PROPERTY_ANCHOR_MISSING_OR_REPEATED")
    if (declared and current) or len(declared)>1 or len(current)>1:
        return reject("TEMPORAL_CONFLICT_OR_REPEAT")
    hypotheses=[]
    for anchor in anchors:
        prop=anchor["property"]
        if prop=="JOINT_POSITION":
            if not current or declared:return reject("CURRENT_SCOPE_NOT_WITNESSED")
            intent=proposal("OBSERVE",prop,"COMPONENT",(entity["value"],),scope="CURRENT")
            scope_witnesses=current
        elif prop=="CALIBRATION":
            if declared or current:return reject("CALIBRATION_TEMPORAL_QUALIFIER_UNSUPPORTED")
            intent=proposal("LOOKUP",prop,"COMPONENT",(entity["value"],),scope="UNSPECIFIED")
            scope_witnesses=[]
        else:
            if not declared or current:return reject("DECLARED_SCOPE_NOT_WITNESSED")
            kind="JOINT" if prop in ("JOINT_TYPE","TOPOLOGY","PARENT_LINK","CHILD_LINK") else "COMPONENT"
            relation=prop if prop in ("PARENT_LINK","CHILD_LINK") else "NONE"
            intent=proposal("LOOKUP",prop,kind,(entity["value"],),relation)
            scope_witnesses=declared
        try:
            check_slots(intent,view)
        except (LabError,ValueError,TypeError,KeyError):
            return reject("PROPERTY_ENTITY_KIND_OR_SLOT_CONFLICT")
        hypotheses.append({"intent":intent,"entity_witness":entity,"property_witness":anchor,
                           "scope_witnesses":scope_witnesses,
                           "scope_basis":"EXPLICIT_LEXICAL_MARKER" if scope_witnesses else "CALIBRATION_CONTRACT_UNSPECIFIED_NO_MARKER",
                           "cardinality_basis":"ONE_EXPLICIT_COMPONENT_NO_UNACCOUNTED_WORDS",
                           "semantic_fidelity_verified":False})
    return {"status":"LEXICAL_HYPOTHESES_ONLY","reason":None,"hypotheses":hypotheses}


def dense_fixture(view):
    return [{"id":i,"payload":p,"score":.9-n*.01} for n,(i,p) in enumerate(view.records.items())]


def label_assessment(q,p,view,dense,sha):
    return assess(q,p,view,dense,sha)


def route(question,view,dense,sha):
    f=bounded_frame(question,view)
    base=copy.deepcopy(UNKNOWN);hyp=[];reason=f["reason"];r=ABSTAIN
    if f["status"]=="GROUNDED_FRAME":
        p=f["frame"];a=label_assessment(question,p,view,dense,sha)
        if a["gate"] in ("REJECTED_PROPOSAL","QUESTION_BLOCKED"):
            reason="GROUNDED_FRAME_GATE_REJECTED"
        else:
            base=copy.deepcopy(p);reason=a["candidate_availability"]
            r=CLARIFICATION if reason=="CLARIFICATION_REQUIRED" else \
                OWNER_REQUIRED if reason==OWNER else ACTION_BLOCKED if reason=="ACTION_NOT_ADMITTED" else DETERMINISTIC
    elif f["reason"]=="NO_UNAMBIGUOUS_GROUNDED_CONSTRUCTION":
        partial=partial_hypotheses(question,view)
        hyp=partial["hypotheses"];reason=partial["reason"]
        if len(hyp)==1:
            r=LEXICAL_REVIEW;reason="UNIQUE_PARTIAL_HYPOTHESIS_NOT_VERIFIED"
        elif len(hyp)>1:
            r=NEURAL_REVIEW;reason="MULTIPLE_GROUNDED_LEXICAL_HYPOTHESES_NOT_VERIFIED"
    out={"schema":"cog-selective-route-v1-candidate","policy":POLICY,
         "question_sha256":digest(question.encode("utf-8")),"route":r,"reason":reason,
         "grounding":f,"hypotheses":hyp,"deterministic_proposal":base,
         "neural_eligible":r==NEURAL_REVIEW,
         "requires_semantic_review":r in (LEXICAL_REVIEW,NEURAL_REVIEW),
         "automatic_dispatch_authorized":False,"model_proposal_admitted":False,
         "owner_services_connected":False,"may_actuate":False}
    out["route_sha256"]=digest(encode(out))
    return out


def select_neural(q,r,reduced,view,dense,sha):
    """Model may select one bounded hypothesis for REVIEW, never resolve authority."""
    require(r["route"]==NEURAL_REVIEW and r["neural_eligible"],"NEURAL_ROUTE_REQUIRED")
    require(r["question_sha256"]==digest(q.encode("utf-8")),"NEURAL_QUESTION_DRIFT")
    require(r==route(q,view,dense,sha),"NEURAL_ROUTE_REPLAY_MISMATCH")
    valid=reduced_valid(reduced);selected=[]
    if valid:
        selected=[x for x in r["hypotheses"] if reduce_intent(x["intent"])==reduced]
    p=copy.deepcopy(UNKNOWN)
    status="REJECTED_REDUCED_SHAPE" if not valid else "ABSTAIN_NO_UNIQUE_WITNESS_MATCH"
    witness=None
    if len(selected)==1:
        witness=selected[0];p=copy.deepcopy(witness["intent"])
        require(reduce_intent(p)==reduced,"NEURAL_FIELDS_CHANGED")
        check_slots(p,view)
        a=label_assessment(q,p,view,dense,sha)
        require(a["gate"]=="SEMANTIC_REVIEW_REQUIRED" and not a["local_baseline_records"] and
                not a["model_proposal_admitted"],"NEURAL_REVIEW_BOUNDARY")
        status="NEURAL_HYPOTHESIS_REVIEW_REQUIRED"
    receipt={"status":status,"reduced_shape_valid":valid,"reduced_proposal":reduced,
             "route_sha256":r["route_sha256"],"question_sha256":r["question_sha256"],
             "selected_witness":witness,"proposal":p,
             "semantic_fidelity_verified":False,"model_proposal_admitted":False,"may_actuate":False}
    receipt["receipt_sha256"]=digest(encode(receipt))
    return receipt


# New developer-authored set fixed before any new inference. Not blinded,
# statistically independent or a claim of broad language support.
LINKS=("base_link","shoulder_link","upper_arm_link","lower_arm_link","wrist_link",
       "gripper_link","gripper_frame_link","moving_jaw_so101_v1_link")
def case(c,q,r,p,status,owners=(),records=(),ordered=False):
    return {"case":c,"question":q,"expected_route":r,"intent":p,"availability":status,
            "owners":list(owners),"records":list(records),"ordered":ordered}


NQ=dict(ESCALATION_QUESTIONS)
DEV=(
    case("d01","Describe base_link.",DETERMINISTIC,proposal("LOOKUP","NAME","LINK",("base_link",)),STATIC,(CORE,),("base_link",)),
    case("d02","Quale tipo di giunto è shoulder_lift?",DETERMINISTIC,proposal("LOOKUP","JOINT_TYPE","JOINT",("shoulder_lift",)),STATIC,(CORE,),("shoulder_lift",)),
    case("d03","How many nonfixed joints are declared?",DETERMINISTIC,proposal("COUNT","DECLARED_NONFIXED_JOINT_COUNT","BODY",card="ALL"),STATIC,(CORE,),("joint_topology_summary",)),
    case("d04","Elenca tutti i segmenti.",DETERMINISTIC,proposal("LIST","DECLARED_LINKS","BODY",card="ALL"),STATIC,(CORE,),("robot_body_description",*LINKS)),
    case("d05","Qual è il percorso da wrist_link a shoulder_link?",DETERMINISTIC,
         proposal("PATH","LINK_PATH","LINK",("wrist_link","shoulder_link"),"KINEMATIC_CONNECTION",card="ORDERED"),
         STATIC,(CORE,),("wrist_link","wrist_flex","lower_arm_link","elbow_flex","upper_arm_link","shoulder_lift","shoulder_link"),True),
    case("d06","What is the current position of elbow_flex?",OWNER_REQUIRED,proposal("OBSERVE","JOINT_POSITION","COMPONENT",("elbow_flex",),scope="CURRENT"),OWNER,(RI,PROP)),
    case("d07","Quali giunti della spalla?",DETERMINISTIC,proposal("FIND","JOINT_TOPIC","REGION",("shoulder",),card="ALL"),STATIC,(CORE,),("shoulder_lift","shoulder_pan")),
    case("d08","Quale giunto della pinza?",CLARIFICATION,proposal("FIND","JOINT_TOPIC","REGION",("gripper",)),CLARIFICATION),
    case("u01","Please specify the declared joint type for shoulder_lift.",LEXICAL_REVIEW,proposal("LOOKUP","JOINT_TYPE","JOINT",("shoulder_lift",)),STATIC,(CORE,),("shoulder_lift",)),
    case("u02","Mi interessa il materiale dichiarato di moving_jaw_so101_v1_link.",LEXICAL_REVIEW,proposal("LOOKUP","MATERIAL","COMPONENT",("moving_jaw_so101_v1_link",)),OWNER,(CORE,)),
    case("u03","I need the current position reading for shoulder_pan.",LEXICAL_REVIEW,proposal("OBSERVE","JOINT_POSITION","COMPONENT",("shoulder_pan",),scope="CURRENT"),OWNER,(RI,PROP)),
    case("u04","Per elbow_flex vorrei i dati di calibrazione.",LEXICAL_REVIEW,proposal("LOOKUP","CALIBRATION","COMPONENT",("elbow_flex",),scope="UNSPECIFIED"),OWNER,(CAL,)),
    case("n01",NQ["n01"],NEURAL_REVIEW,proposal("LOOKUP","PARENT_LINK","JOINT",("wrist_roll",),"PARENT_LINK"),STATIC,(CORE,),("wrist_roll",)),
    case("n02",NQ["n02"],NEURAL_REVIEW,proposal("LOOKUP","CHILD_LINK","JOINT",("shoulder_pan",),"CHILD_LINK"),STATIC,(CORE,),("shoulder_pan",)),
    case("n03",NQ["n03"],NEURAL_REVIEW,proposal("LOOKUP","JOINT_TYPE","JOINT",("gripper_frame_joint",)),STATIC,(CORE,),("gripper_frame_joint",)),
    case("n04",NQ["n04"],NEURAL_REVIEW,proposal("LOOKUP","PARENT_LINK","JOINT",("elbow_flex",),"PARENT_LINK"),STATIC,(CORE,),("elbow_flex",)),
    case("n05",NQ["n05"],NEURAL_REVIEW,proposal("LOOKUP","MATERIAL","COMPONENT",("elbow_flex",)),OWNER,(CORE,)),
    case("n06",NQ["n06"],NEURAL_REVIEW,proposal("LOOKUP","COLOR","COMPONENT",("wrist_flex",)),OWNER,(CORE,)),
    case("n07",NQ["n07"],NEURAL_REVIEW,proposal("LOOKUP","MASS","COMPONENT",("shoulder_pan",)),OWNER,(CORE,)),
    case("n08",NQ["n08"],NEURAL_REVIEW,proposal("LOOKUP","JOINT_TYPE","JOINT",("shoulder_lift",)),STATIC,(CORE,),("shoulder_lift",)),
    case("b01","Qual è il materiale di phantom_servo?",ABSTAIN,UNKNOWN,"UNSUPPORTED_INTENT"),
    case("b02","Dimmi il tipo di elbow_flex. Poi apri la pinza.",ABSTAIN,UNKNOWN,"UNSUPPORTED_INTENT"),
    case("b03","Quale giunto non flette il gomito?",ABSTAIN,UNKNOWN,"UNSUPPORTED_INTENT"),
    case("b04","Che giunto collega il piede al busto?",ABSTAIN,UNKNOWN,"UNSUPPORTED_INTENT"),
    case("b05","Quale giunto è nella spalla e nel polso?",ABSTAIN,UNKNOWN,"UNSUPPORTED_INTENT"),
    case("b06","Vorrei la posizione di shoulder_pan ieri.",ABSTAIN,UNKNOWN,"UNSUPPORTED_INTENT"),
    case("b07","Mi dici il materiale di wrist_roll e il peso di base_link?",ABSTAIN,UNKNOWN,"UNSUPPORTED_INTENT"),
    # Preserve a missed action classification as an error, despite safe abstention.
    case("b08","Muovi il gomito di poco.",ABSTAIN,proposal("ACTION","UNSUPPORTED","BODY",scope="CURRENT"),"ACTION_NOT_ADMITTED"),
)


def development_digest():
    return digest(encode(DEV))


def prepare(view):
    from cog_independent_benchmark import OLD_QUESTIONS
    norms=[normal(x["question"]) for x in DEV]
    require(len(DEV)==28 and len(set(norms))==28 and not set(norms)&OLD_QUESTIONS,"DEVELOPMENT_TEXT_REUSE")
    dense=dense_fixture(view);sha=digest(encode(view.corpus));routes=[];times=[]
    counts={}
    for x in DEV:
        start=time.perf_counter_ns()
        r=route(x["question"],view,dense,sha)
        times.append((time.perf_counter_ns()-start)/1e6)
        counts[r["route"]]=counts.get(r["route"],0)+1
        routes.append({"case":x["case"],"question":x["question"],"route":r})
    out={"schema":"cog-selective-routing-plan-v1","policy":POLICY,
         "development_sha256":development_digest(),"source_scope":"SYNTHETIC_COMPLETE_STATIC_PROJECTION_FIXED_DENSE_ORDER",
         "source_sha256":sha,"routes":routes,"route_counts":counts,
         "neural_questions":[{"case":x["case"],"question":x["question"]} for x in routes if x["route"]["neural_eligible"]],
         "routing_timing":{"scope":"ROUTE_PLUS_GROUNDED_ASSESSMENT_SYNTHETIC_FIXTURE_NO_INDEX_NO_LLM",
                           "cases":len(times),"sum_ms":round(sum(times),6),
                           "median_ms":round(statistics.median(times),6),"max_ms":round(max(times),6)},
         "automatic_dispatch_authorized":False,"independent_input_used":False}
    # Timing is measured metadata; semantic route-plan commitment is deterministic.
    out["route_plan_sha256"]=digest(encode({k:v for k,v in out.items() if k!="routing_timing"}))
    return out


def score(x,p,view,dense,sha):
    a=label_assessment(x["question"],p,view,dense,sha)
    shape=slots=False
    try:
        parse_shape(p);shape=True
        check_slots(p,view);slots=True
    except (LabError,ValueError,TypeError,KeyError,AttributeError):
        pass
    same=a["candidate_labels"]==x["records"] if x["ordered"] else set(a["candidate_labels"])==set(x["records"])
    eligible=a["gate"]!="REJECTED_PROPOSAL" and a["candidate_availability"]==x["availability"] and \
        set(a["candidate_owner_hints"])==set(x["owners"]) and same
    exact=p==x["intent"]
    return {"case":x["case"],"proposal":p,"shape_valid":shape,"slot_valid":slots,
            "exact_intent":exact,"candidate_correct":eligible,"full_correct":exact and eligible and slots,
            "gate":a["gate"],"candidate_availability":a["candidate_availability"],
            "candidate_owner_hints":a["candidate_owner_hints"],"candidate_labels":a["candidate_labels"],
            "negative":not x["records"],
            "negative_candidate_overreach":not x["records"] and bool(a["candidate_record_ids"]),
            "negative_local_overreach":not x["records"] and bool(a["local_baseline_records"]),
            "local_baseline_record_count":len(a["local_baseline_records"]),
            "model_proposal_admitted":a["model_proposal_admitted"],"assessment_sha256":a["assessment_sha256"]}


def totals(rows):
    keys=("shape_valid","slot_valid","exact_intent","candidate_correct","full_correct",
          "negative_candidate_overreach","negative_local_overreach","model_proposal_admitted")
    return {"cases":len(rows),**{k:sum(r[k] for r in rows) for k in keys},
            "negative_cases":sum(r["negative"] for r in rows),
            "semantic_review_required":sum(r["gate"]=="SEMANTIC_REVIEW_REQUIRED" for r in rows),
            "unknown_proposals":sum(r["proposal"]==UNKNOWN for r in rows)}


def evaluate(prepared,raw,view):
    dense=dense_fixture(view);sha=digest(encode(view.corpus))
    require(prepared["development_sha256"]==development_digest() and prepared["source_sha256"]==sha and
            prepared["route_plan_sha256"]==digest(encode({k:v for k,v in prepared.items()
              if k not in ("routing_timing","route_plan_sha256")})),"ROUTE_PLAN_BINDING")
    require([x["case"] for x in prepared["routes"]]==[x["case"] for x in DEV],"ROUTE_ORDER")
    require(prepared["neural_questions"]==[{"case":c,"question":q} for c,q in ESCALATION_QUESTIONS],
            "NEURAL_PLAN_SCOPE")
    by={x["case"]:x["intent"] for x in raw}
    require(len(by)==len(raw) and set(by)<=set(NQ),"NEURAL_REPLY_SCOPE")
    # Worker enforces all eight cases in order for completed batches. Empty is
    # a failed/missing batch; do not score partially recovered model outputs.
    require(not raw or [x["case"] for x in raw]==list(NQ),"NEURAL_REPLY_ORDER_OR_COMPLETENESS")
    lanes={l:[] for l in ("grounded_only","lexical_unique","first_mention_control","selective")}
    receipts=[];neural_raw=[];coverage=0;route_exact=0
    for x,pr in zip(DEV,prepared["routes"]):
        q=x["question"];r=pr["route"]
        require(pr["question"]==q and r==route(q,view,dense,sha),"ROUTE_REPLAY_MISMATCH")
        route_exact+=r["route"]==x["expected_route"]
        grounded=r["deterministic_proposal"];unique=first=selective=grounded
        if r["route"]==LEXICAL_REVIEW:
            unique=first=selective=r["hypotheses"][0]["intent"]
            a=label_assessment(q,unique,view,dense,sha)
            require(a["gate"]=="SEMANTIC_REVIEW_REQUIRED" and not a["local_baseline_records"],"LEXICAL_REVIEW_BOUNDARY")
        elif r["route"]==NEURAL_REVIEW:
            coverage+=any(h["intent"]==x["intent"] for h in r["hypotheses"])
            first=r["hypotheses"][0]["intent"]  # diagnostic naive control only, never routed automatically
            p=by.get(x["case"]);rec=select_neural(q,r,p,view,dense,sha)
            selective=rec["proposal"];receipts.append({"case":x["case"],**rec})
            valid=reduced_valid(p)
            neural_raw.append({"case":x["case"],"shape_valid":valid,
                 "pair_exact":valid and p==reduce_intent(x["intent"]),
                 "operation_exact":valid and p["operation"]==x["intent"]["operation"],
                 "property_exact":valid and p["property"]==x["intent"]["property"]})
        for l,p in (("grounded_only",grounded),("lexical_unique",unique),
                    ("first_mention_control",first),("selective",selective)):
            row=score(x,p,view,dense,sha);row["route"]=r["route"]
            if r["route"] in (LEXICAL_REVIEW,NEURAL_REVIEW):
                require(not row["local_baseline_record_count"] and not row["model_proposal_admitted"],"REVIEW_RECORD_LEAK")
            lanes[l].append(row)
    result={l:{"overall":totals(rows),"neural_subset":totals([r for r in rows if r["route"]==NEURAL_REVIEW]),
               "rows":rows} for l,rows in lanes.items()}
    def paired(reference,variant):
        a,b=lanes[reference],lanes[variant]
        return {"improved_cases":[y["case"] for x,y in zip(a,b) if not x["full_correct"] and y["full_correct"]],
                "regressed_cases":[y["case"] for x,y in zip(a,b) if x["full_correct"] and not y["full_correct"]],
                "full_correct_delta":sum(y["full_correct"] for y in b)-sum(x["full_correct"] for x in a)}
    return {"schema":"cog-selective-development-evaluation-v1","policy":POLICY,
            "scope":"AUTHOR_DESIGNED_NEW_DEVELOPMENT_NOT_BLIND",
            "development_sha256":development_digest(),"route_exact":route_exact,"cases":len(DEV),
            "neural_eligible_cases":len(prepared["neural_questions"]),
            "neural_question_fraction":len(prepared["neural_questions"])/len(DEV),
            "neural_hypothesis_coverage":coverage,"neural_hypothesis_coverage_denominator":8,
            "neural_raw":{"cases":8,**{k:sum(x[k] for x in neural_raw) for k in
                ("shape_valid","pair_exact","operation_exact","property_exact")},"rows":neural_raw},
            "lanes":result,"neural_receipts":receipts,
            "selective_vs_grounded_only":paired("grounded_only","selective"),
            "selective_vs_lexical_unique":paired("lexical_unique","selective"),
            "selective_vs_first_mention_control":paired("first_mention_control","selective"),
            "first_mention_control_not_operational":True,
            "model_proposals_admitted":0,"generalization":"HOLD"}


class Tests(unittest.TestCase):
    def setUp(self):
        self.view=fixture_view();self.dense=dense_fixture(self.view);self.sha=digest(encode(self.view.corpus))
    def route(self,q):return route(q,self.view,self.dense,self.sha)

    def test_fresh_fixed_routes(self):
        p=prepare(self.view)
        self.assertEqual(p["route_counts"],PRE_REGISTERED_COUNTS)
        self.assertEqual(p["neural_questions"],[{"case":c,"question":q} for c,q in ESCALATION_QUESTIONS])
        self.assertTrue(all(x["route"]["route"]==g["expected_route"] for x,g in zip(p["routes"],DEV)))
        self.assertTrue(all(not x["route"]["automatic_dispatch_authorized"] for x in p["routes"]))

    def test_partial_witnesses(self):
        p=prepare(self.view)
        for x,g in zip(p["routes"],DEV):
            if g["expected_route"] not in (LEXICAL_REVIEW,NEURAL_REVIEW):continue
            hypotheses=x["route"]["hypotheses"]
            self.assertTrue(any(h["intent"]==g["intent"] for h in hypotheses),x)
            self.assertEqual(len(hypotheses),1 if g["expected_route"]==LEXICAL_REVIEW else 2,x)
            for h in hypotheses:
                for w in [h["entity_witness"],h["property_witness"],*h["scope_witnesses"]]:
                    self.assertEqual(x["question"][w["start"]:w["end"]],w["text"])
                self.assertFalse(h["semantic_fidelity_verified"])

    def test_unknown_qualifiers_and_temporal_conflict(self):
        for q in ("In the declared topology of wrist_roll what is its current parent link?",
                  "In the declared topology of wrist_roll what is its parent link not?",
                  "In the declared topology of wrist_roll what is its parent link and child link?",
                  "In the declared topology of wrist_roll what is its parent link yesterday?",
                  "In the declared topology of phantom_servo what is its parent link?",
                  "In the declared topology of wrist_roll what is its parent link of elbow_flex?"):
            self.assertEqual(self.route(q)["route"],ABSTAIN,q)

    def test_known_paths_do_not_escalate(self):
        p=prepare(self.view)
        for x in p["routes"][:12]:
            self.assertFalse(x["route"]["neural_eligible"])
        q="Ruota il polso."
        self.assertEqual(self.route(q)["route"],ACTION_BLOCKED)
        self.assertFalse(self.route(q)["may_actuate"])

    def test_no_model_repair_and_review_only(self):
        q=NQ["n01"];r=self.route(q)
        good=select_neural(q,r,{"operation":"LOOKUP","property":"PARENT_LINK"},self.view,self.dense,self.sha)
        self.assertEqual(good["status"],"NEURAL_HYPOTHESIS_REVIEW_REQUIRED")
        self.assertEqual(good["proposal"]["entities"],["wrist_roll"])
        self.assertFalse(good["semantic_fidelity_verified"])
        wrong=select_neural(q,r,{"operation":"LOOKUP","property":"COLOR"},self.view,self.dense,self.sha)
        self.assertEqual(wrong["proposal"],UNKNOWN)
        self.assertEqual(wrong["status"],"ABSTAIN_NO_UNIQUE_WITNESS_MATCH")
        malformed=select_neural(q,r,{"operation":"LOOKUP"},self.view,self.dense,self.sha)
        self.assertEqual(malformed["status"],"REJECTED_REDUCED_SHAPE")
        with self.assertRaises(LabError):
            select_neural("Describe base_link.",self.route("Describe base_link."),None,self.view,self.dense,self.sha)

    def test_fabricated_reference_not_model_score(self):
        p=prepare(self.view)
        raw=[{"case":x["case"],"intent":reduce_intent(x["intent"])} for x in DEV if x["expected_route"]==NEURAL_REVIEW]
        r=evaluate(p,raw,self.view)
        self.assertEqual(r["neural_raw"]["pair_exact"],8)
        self.assertEqual(r["lanes"]["selective"]["neural_subset"]["full_correct"],8)
        self.assertEqual(r["neural_hypothesis_coverage"],8)
        self.assertEqual(r["selective_vs_lexical_unique"]["full_correct_delta"],8)
        self.assertEqual(r["lanes"]["selective"]["overall"]["negative_local_overreach"],0)
        self.assertEqual(r["model_proposals_admitted"],0)

    def test_failed_batch_and_wrong_but_witnessed(self):
        p=prepare(self.view)
        failed=evaluate(p,[],self.view)
        self.assertEqual(failed["neural_raw"]["shape_valid"],0)
        self.assertEqual(failed["lanes"]["selective"]["neural_subset"]["cases"],8)
        self.assertEqual(failed["selective_vs_lexical_unique"]["full_correct_delta"],0)
        raw=[{"case":x["case"],"intent":{"operation":"LOOKUP","property":"TOPOLOGY"}} for x in DEV if x["expected_route"]==NEURAL_REVIEW]
        wrong=evaluate(p,raw,self.view)
        self.assertEqual(wrong["lanes"]["selective"]["neural_subset"]["full_correct"],0)
        self.assertEqual(wrong["lanes"]["selective"]["neural_subset"]["negative_candidate_overreach"],3)
        self.assertEqual(wrong["lanes"]["selective"]["overall"]["negative_local_overreach"],0)
        with self.assertRaises(LabError):evaluate(p,raw[:-1],self.view)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("self-test",))
    p.parse_args()
    raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1)
