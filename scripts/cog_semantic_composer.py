#!/usr/bin/env python3
"""Development-only factorized intent composition; explicit grounded frames, no authority."""
import argparse
import copy
from pathlib import Path
import re
import tempfile
import unittest

from cog_local_knowledge import LabError, digest, encode, projection, fixture_profile, fixture_legacy_profile
from cog_hybrid_retrieval import CorpusView, normal
from cog_epistemic_intent import REGIONS, REGION_RE, read_intent, Op
from cog_model_assisted_intent import (
    PILOT, PROPERTIES, UNKNOWN, proposal, from_intent, check_slots,
)

POLICY="cog-ai-01b3c2a4-grounded-composer-v1"
HARD_BLOCKERS={"UNKNOWN_ENTITY","COMPOUND_OR_UNSUPPORTED_SYNTAX",
               "UNSUPPORTED_CHARACTERS","UNSUPPORTED_LANGUAGE"}
# Raw offsets are Python Unicode code-point offsets into the exact question.
TOKEN=re.compile(r"\b\w+\b",re.UNICODE)
OPS={x.value for x in Op}
PROPS=set(PROPERTIES)


def fixture_view():
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"fixture"
        fixture_profile(path);fixture_legacy_profile(path)
        corpus=projection(path,True)
    return CorpusView(corpus)


def reduced_valid(p):
    return type(p) is dict and set(p)=={"operation","property"} and \
        type(p["operation"]) is str and p["operation"] in OPS and \
        type(p["property"]) is str and p["property"] in PROPS


def reduce_intent(p):
    return {k:p[k] for k in ("operation","property")}


def mentions(question,view):
    out=[]
    for m in TOKEN.finditer(question):
        raw=m.group();t=raw.casefold()
        if t in view.names:
            out.append({"kind":"JOINT" if t in view.joints else "LINK",
                        "value":t,"basis":"EXACT_DECLARED_IDENTIFIER",
                        "start":m.start(),"end":m.end(),"text":raw})
        elif "_" in t:
            out.append({"kind":"FOREIGN","value":t,"basis":"UNRESOLVED_IDENTIFIER",
                        "start":m.start(),"end":m.end(),"text":raw})
        if t in REGIONS:
            out.append({"kind":"REGION","value":REGIONS[t],"basis":"CONTROLLED_REGION_ALIAS",
                        "start":m.start(),"end":m.end(),"text":raw})
    return out


def reject(reason,found=()):
    return {"status":"ABSTAIN","reason":reason,"mentions":list(found),
            "frame":None,"rule":None,"entity_witnesses":[]}


def bounded_frame(question,view):
    """Conservative syntax witness, independent of model output and expected answers.
    Existing B.3B recognized forms are retained; a few new *whole constructions*
    cover declared description, present vision, present effort and naming hints.
    This is not arbitrary natural-language entailment.
    """
    try:
        base=read_intent(question,view)
        q=normal(question)
        found=mentions(question,view)
    except (LabError,ValueError,TypeError):
        return reject("INVALID_QUESTION")
    if any(m["kind"]=="FOREIGN" for m in found):
        return reject("FOREIGN_IDENTIFIER",found)
    if base.operation==Op.UNKNOWN and base.reason in HARD_BLOCKERS:
        return reject(base.reason,found)
    # Do not let normalization discard extra punctuation or compound clauses.
    if not re.fullmatch(r"[\w\s'’?.!]+",question,re.UNICODE):
        return reject("UNSUPPORTED_SURFACE_FORM",found)
    frame=None;rule=None
    if base.operation!=Op.UNKNOWN:
        frame=from_intent(base)
        rule="B3B_WHOLE_CONSTRUCTION"
    else:
        # New bounded full-construction families; no exact pilot-ID branches.
        if (re.fullmatch(r"(?:raccontami|spiegami|descrivi) (?:la tua|la) (?:anatomia|struttura|configurazione) (?:robotica|corporea|del robot)",q)
                or re.fullmatch(r"(?:describe|tell me about|explain) (?:your|the robot s) (?:robotic anatomy|body structure|declared structure)",q)):
            frame=proposal("DESCRIBE","BODY_STRUCTURE","BODY",card="ALL")
            rule="DECLARED_BODY_DESCRIPTION_CONSTRUCTION"
        elif (re.fullmatch(r"(?:riesci a|puoi) vedere (?:qualcosa|alcunche) (?:in questo momento|adesso|ora)",q)
                or re.fullmatch(r"(?:can you see|are you seeing) (?:anything|something) (?:right now|at the moment|now)",q)):
            frame=proposal("OBSERVE","VISUAL_OBSERVATION","BODY",scope="CURRENT")
            rule="CURRENT_VISUAL_QUERY_CONSTRUCTION"
        else:
            m=re.fullmatch(rf"quanto sforzo (?:eserciti|applichi) (?:sul|sulla|su) ({REGION_RE})(?: (?:adesso|ora|in questo momento))?",q)
            if not m:
                m=re.fullmatch(rf"how much effort (?:are you applying|do you apply) (?:at|on|to) (?:the )?({REGION_RE}) (?:right now|now)",q)
            if m:
                frame=proposal("OBSERVE","DYNAMIC_EFFORT","REGION",(REGIONS[m[1]],),scope="CURRENT")
                rule="PRESENT_EFFORT_QUERY_CONSTRUCTION"
            else:
                m=re.fullmatch(rf"che snodo fa girare (?:il|la|lo) ({REGION_RE})",q)
                if m:
                    frame=proposal("FIND","JOINT_NAME_MATCH","REGION",(REGIONS[m[1]],),"rotation")
                    rule="EXPLICIT_REGION_NAMING_HINT_CONSTRUCTION"
    if frame is None:
        # E.g. mano/hand is not a verified alias of wrist in the admitted model.
        return reject("NO_UNAMBIGUOUS_GROUNDED_CONSTRUCTION",found)
    try:
        check_slots(frame,view)
    except (LabError,ValueError,TypeError,KeyError):
        return reject("FRAME_SLOT_REJECTED",found)
    witnesses=[]
    for entity in frame["entities"]:
        kind=frame["entity_kind"]
        allowed={"JOINT","LINK"} if kind=="COMPONENT" else {kind}
        choices=[m for m in found if m["kind"] in allowed and m["value"]==entity]
        if len(choices)!=1:
            return reject("ENTITY_MENTION_NOT_UNIQUE_OR_NOT_EXPLICIT",found)
        witnesses.append(choices[0])
    # Different aliases on the same span (e.g. gripper) are not an extra entity.
    # No extra component/region mentions are silently dropped. The inherited
    # ACTION contract intentionally uses BODY/empty entities, never a motion plan;
    # retain its lexical mentions even though they are not final entity slots.
    covered={(x["start"],x["end"]) for x in witnesses}
    if frame["operation"]!="ACTION" and any((m["start"],m["end"]) not in covered for m in found):
        return reject("UNACCOUNTED_ENTITY_MENTION",found)
    if frame["cardinality"]=="ORDERED" and [x["start"] for x in witnesses]!=sorted(x["start"] for x in witnesses):
        return reject("ENTITY_ORDER_NOT_GROUNDED",found)
    return {"status":"GROUNDED_FRAME","reason":None,"rule":rule,"frame":frame,
            "mentions":found,"entity_witnesses":witnesses,
            "construction_witness":{"start":0,"end":len(question),"text":question},
            "scope_basis":"WHOLE_CONSTRUCTION_NOT_OBSERVATION",
            "cardinality_basis":"WHOLE_CONSTRUCTION_AND_TYPED_CONTRACT"}


def compose(question,reduced,view):
    frame=bounded_frame(question,view)
    valid=reduced_valid(reduced)
    # No alternate interpretation on a model/frame mismatch. Canonical UNKNOWN
    # is an explicit abstention, never a repaired or admitted positive proposal.
    out=None;reason=None
    if not valid:
        status="REJECTED_REDUCED_SHAPE";reason="REDUCED_FIELDS_OR_ENUM"
    elif frame["status"]!="GROUNDED_FRAME":
        out=copy.deepcopy(UNKNOWN);status="ABSTAIN_NO_FRAME";reason=frame["reason"]
    elif reduced!=reduce_intent(frame["frame"]):
        out=copy.deepcopy(UNKNOWN);status="ABSTAIN_MODEL_FRAME_CONFLICT";reason="OPERATION_OR_PROPERTY_DISAGREES"
    else:
        out=copy.deepcopy(frame["frame"]);status="COMPOSED"
        check_slots(out,view)
        # Exact two model fields retained without correction.
        if reduce_intent(out)!=reduced:
            raise RuntimeError("MODEL_FIELDS_MUTATED")
    receipt={"schema":"cog-grounded-composition-receipt-v1","policy":POLICY,
             "question_sha256":digest(question.encode("utf-8")),
             "reduced_proposal":reduced,"reduced_shape_valid":valid,
             "grounding":frame,"status":status,"reason":reason,
             "final_intent":out,"model_proposal_admitted":False,
             "semantic_fidelity_verified":False,"may_actuate":False,
             "owner_services_connected":False,"current_observation":False}
    receipt["receipt_sha256"]=digest(encode(receipt))
    return receipt


def compose_pilot_rows(rows):
    view=fixture_view()
    by_case={x["case"]:x["intent"] for x in rows}
    if len(by_case)!=len(rows) or not set(by_case)<=set(x[0] for x in PILOT):
        raise LabError("COMPOSITION_CASE_SCOPE")
    receipts=[];out=[]
    for case,q,*_ in PILOT:
        r=compose(q,by_case.get(case),view)
        receipts.append({"case":case,**r})
        if r["final_intent"] is not None:
            out.append({"case":case,"intent":r["final_intent"]})
    return {"receipts":receipts,"proposals":out}


def frame_only_pilot():
    """Deterministic control: same frames, but no model to veto a frame."""
    view=fixture_view();rows=[];receipts=[]
    for case,q,*_ in PILOT:
        f=bounded_frame(q,view)
        p=f["frame"] if f["status"]=="GROUNDED_FRAME" else copy.deepcopy(UNKNOWN)
        rows.append({"case":case,"intent":p})
        receipts.append({"case":case,"question_sha256":digest(q.encode("utf-8")),
                         "grounding":f,"final_intent":p,"model_used":False})
    return {"proposals":rows,"receipts":receipts}


def reduced_accuracy(rows):
    by_case={x["case"]:x["intent"] for x in rows}
    r=[]
    for case,_,expected,*_ in PILOT:
        p=by_case.get(case);ok=reduced_valid(p)
        r.append({"case":case,"shape_valid":ok,
                  "operation_exact":ok and p["operation"]==expected["operation"],
                  "property_exact":ok and p["property"]==expected["property"],
                  "pair_exact":ok and p==reduce_intent(expected)})
    return {"cases":8,**{k:sum(x[k] for x in r) for k in
            ("shape_valid","operation_exact","property_exact","pair_exact")},"rows":r}


class Tests(unittest.TestCase):
    def setUp(self):
        self.view=fixture_view()

    def test_exact_identifier_witness(self):
        q="Qual è il materiale di wrist_roll?"
        r=compose(q,{"operation":"LOOKUP","property":"MATERIAL"},self.view)
        self.assertEqual(r["status"],"COMPOSED")
        self.assertEqual(r["final_intent"]["entities"],["wrist_roll"])
        w=r["grounding"]["entity_witnesses"][0]
        self.assertEqual(q[w["start"]:w["end"]],"wrist_roll")
        self.assertEqual(w["basis"],"EXACT_DECLARED_IDENTIFIER")
        self.assertEqual(r["final_intent"]["entity_kind"],"COMPONENT")

    def test_region_span_and_declared_naming_hint(self):
        q="Che snodo fa girare il polso?"
        r=compose(q,{"operation":"FIND","property":"JOINT_NAME_MATCH"},self.view)
        self.assertEqual(r["status"],"COMPOSED")
        self.assertEqual(r["final_intent"]["entities"],["wrist"])
        self.assertEqual(r["final_intent"]["scope"],"DECLARED")
        self.assertEqual(r["final_intent"]["relation"],"rotation")
        self.assertEqual(r["grounding"]["entity_witnesses"][0]["text"],"polso")

    def test_hand_not_silently_mapped_to_wrist(self):
        q="Che snodo fa girare la mano?"
        r=compose(q,{"operation":"FIND","property":"JOINT_NAME_MATCH"},self.view)
        self.assertEqual(r["status"],"ABSTAIN_NO_FRAME")
        self.assertEqual(r["final_intent"],UNKNOWN)

    def test_model_property_conflict_not_repaired(self):
        r=compose("Qual è il materiale di wrist_roll?",
                  {"operation":"LOOKUP","property":"JOINT_TYPE"},self.view)
        self.assertEqual(r["status"],"ABSTAIN_MODEL_FRAME_CONFLICT")
        self.assertEqual(r["final_intent"],UNKNOWN)
        self.assertEqual(r["reduced_proposal"]["property"],"JOINT_TYPE")

    def test_malformed_reduced_fields(self):
        for p in (None,{"operation":"LOOKUP"}, {"operation":"FIND","property":"ALIEN"},
                  {"operation":"LOOKUP","property":"MATERIAL","entities":["wrist_roll"]}):
            r=compose("Qual è il materiale di wrist_roll?",p,self.view)
            self.assertEqual(r["status"],"REJECTED_REDUCED_SHAPE")
            self.assertIsNone(r["final_intent"])

    def test_unknown_foreign_compound_negation(self):
        for q in ("Qual è il materiale di alien_joint?",
                  "Qual è il materiale di wrist_roll? Muovi il polso.",
                  "Quale giunto non ruota il polso?",
                  "Qual è il materiale di wrist_roll e shoulder_pan?",
                  "Qual è il materiale di wrist_roll ieri?",
                  "Che snodo fa girare il polso e la spalla?",
                  "Quanto sforzo eserciti sul gomito e sul polso?"):
            r=compose(q,{"operation":"LOOKUP","property":"MATERIAL"},self.view)
            self.assertEqual(r["status"],"ABSTAIN_NO_FRAME",q)
            self.assertEqual(r["final_intent"],UNKNOWN)

    def test_temporal_and_cardinality(self):
        r=compose("Quali articolazioni del polso?",{"operation":"FIND","property":"JOINT_TOPIC"},self.view)
        self.assertEqual(r["final_intent"]["cardinality"],"ALL")
        r=compose("Quale articolazione del polso?",{"operation":"FIND","property":"JOINT_TOPIC"},self.view)
        self.assertEqual(r["final_intent"]["cardinality"],"SINGLE")
        self.assertFalse(r["semantic_fidelity_verified"])
        r=compose("Quale posizione ha wrist_roll?",{"operation":"OBSERVE","property":"JOINT_POSITION"},self.view)
        self.assertEqual(r["final_intent"]["scope"],"CURRENT")
        self.assertFalse(r["current_observation"])

    def test_new_construction_families(self):
        for q,p,expected in (
            ("Describe your robotic anatomy.",{"operation":"DESCRIBE","property":"BODY_STRUCTURE"},[]),
            ("Can you see anything right now?",{"operation":"OBSERVE","property":"VISUAL_OBSERVATION"},[]),
            ("Quanto sforzo applichi sulla spalla?",{"operation":"OBSERVE","property":"DYNAMIC_EFFORT"},["shoulder"])):
            r=compose(q,p,self.view)
            self.assertEqual(r["status"],"COMPOSED",q)
            self.assertEqual(r["final_intent"]["entities"],expected)

    def test_path_witness_order(self):
        r=compose("Qual è il percorso da base_link a gripper_frame_link?",
                  {"operation":"PATH","property":"LINK_PATH"},self.view)
        self.assertEqual(r["status"],"COMPOSED")
        self.assertEqual(r["final_intent"]["entities"],["base_link","gripper_frame_link"])
        self.assertEqual(r["final_intent"]["cardinality"],"ORDERED")

    def test_action_is_non_authorizing(self):
        r=compose("Ruota il polso.",{"operation":"ACTION","property":"UNSUPPORTED"},self.view)
        self.assertEqual(r["status"],"COMPOSED")
        self.assertEqual(r["final_intent"]["entity_kind"],"BODY")
        self.assertEqual(r["final_intent"]["entities"],[])
        self.assertTrue(r["grounding"]["mentions"])
        self.assertFalse(r["may_actuate"])
        self.assertFalse(r["model_proposal_admitted"])

    def test_missing_case_denominator_and_control(self):
        c=frame_only_pilot()
        self.assertEqual(len(c["proposals"]),8)
        self.assertTrue(all(not r["model_used"] for r in c["receipts"]))
        r=compose_pilot_rows([])
        self.assertEqual(r["proposals"],[])
        self.assertEqual(len(r["receipts"]),8)
        self.assertEqual(reduced_accuracy([])["pair_exact"],0)
        self.assertEqual(reduced_accuracy([])["cases"],8)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("self-test",))
    p.parse_args()
    raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1)
