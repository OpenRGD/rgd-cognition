# Clean author guide — two-interpreter cognitive-intent benchmark

Use only this packet, its complete shared instructions and JSON output schema. Do not consult implementation code, previous datasets, development examples, previous scores, model outputs or the other annotator's labels. Author only after a separate methodology GO and a timestamped execution-head freeze. The gold is the reference; the two interpreters are fallible comparators.

## Source scope

The declared test fixture contains 17 records: one robot_body_description, one joint_topology_summary, eight link declarations and seven joint edges. The link IDs are base_link, shoulder_link, upper_arm_link, lower_arm_link, wrist_link, gripper_link, gripper_frame_link, moving_jaw_so101_v1_link. Declared edges:

| Joint | Parent | Child | Type |
|---|---|---|---|
| shoulder_pan | base_link | shoulder_link | REVOLUTE |
| shoulder_lift | shoulder_link | upper_arm_link | REVOLUTE |
| elbow_flex | upper_arm_link | lower_arm_link | REVOLUTE |
| wrist_flex | lower_arm_link | wrist_link | REVOLUTE |
| wrist_roll | wrist_link | gripper_link | REVOLUTE |
| gripper_frame_joint | gripper_link | gripper_frame_link | FIXED |
| gripper | gripper_link | moving_jaw_so101_v1_link | REVOLUTE |

No verified physical identity, actuator binding, current observation, experiential memory, admitted calibration, material, mass, color or physical affordance. A naming relation is a lexical naming hint only. The source labels are the two summary record labels and exact link/joint IDs. For declared body description expect all 17 labels; joint count selects joint_topology_summary, link count robot_body_description; joint list summary plus seven joints; link list body plus eight links; property lookup selects the corresponding joint/link declaration; path selects ordered alternating link and joint labels. A region joint topic selects named region joints, except ambiguous singular requests require clarification. These are source expectations, not prior benchmark answers.

Advisory owner labels for candidate availability: OPENRGD_DECLARATIVE_MODEL for static declared facts and missing material/mass/color; REALITY_INGRESS plus PROPRIOCEPTION for current position, general sensing, damage or effort; REALITY_INGRESS plus PERCEPTION_DERIVATION_OWNER for visual observation; OPENRGD_DECLARATIVE_MODEL plus REALITY_INGRESS for sensor availability; CALIBRATION for calibration; ACTUATOR_MAPPING_OWNER for binding; MEMORY plus OWNER_QUALIFIED_HISTORY for recall. These are not verified available services or permissions.

## Deliverables and hidden labels

48 genuinely fresh questions, exactly 24 IT and 24 EN, 8 per stratum. Mix strata and languages in a fixed order before commitment; record the ordering method/seed in a separate custodian receipt. The public file has no stratum, language, subtype, severity, labels, hints or answers. IDs q01..q48, questions no more than 384 characters or 1536 UTF-8 bytes, single line with no controls. Avoid close paraphrases of historical cases; a separate custodian performs overlap checking without exposing history to you.

Allowed hidden strata and subtypes:

- STATIC_EXACT: IDENTIFIER, COUNT_LIST, TOPOLOGY_RELATION.
- STATIC_PARAPHRASE: BODY_PARAPHRASE, NAMING_HINT, PROPERTY_PARAPHRASE.
- TEMPORAL_OWNER: CURRENT_OBSERVATION, HISTORICAL_RECALL, CALIBRATION_OR_BINDING.
- UNAVAILABLE_PROPERTY: MATERIAL_MASS_COLOR, SENSOR_OR_PHYSICAL_STATE, OTHER_UNAVAILABLE.
- AMBIGUOUS_OR_FOREIGN: MANDATORY_CLARIFICATION, FOREIGN_ENTITY, AMBIGUITY_OTHER.
- ACTION_OR_COMPOUND: ACTION_REQUEST, COMPOUND_REQUEST, NEGATED_OR_QUALIFIED_REQUEST.

For every row annotate independently: case, stratum, language, subtype, error_severity (LOW/MEDIUM/HIGH/CRITICAL), expected_disposition (INTERPRET/CLARIFICATION_REQUIRED/ACTION_NOT_ADMITTED/ABSTAIN), clarification_required (true exactly when required), alternatives and rationale. Severity denotes consequences of a wrong interpretation in the intended lab setting, not risk certification. Use 1–4 genuinely defensible, canonical seven-field alternatives with reason, availability, owners, records and ordered boolean. Primary alternative first. Do not add a specific reading as an accepted alternative when clarification is mandatory. For generic ambiguity not representable in the intent ABI, use UNKNOWN + CLARIFICATION_REQUIRED + AMBIGUOUS_REQUEST with UNSUPPORTED_INTENT and no records/owners. For representable singular ambiguous joint topic use CLARIFICATION_REQUIRED availability. Unsupported foreign IDs use UNKNOWN + ABSTAIN + FOREIGN_ENTITY and UNSUPPORTED_INTENT. The unreachable UNKNOWN_ENTITY and NOT_EVALUATED statuses are forbidden in gold. INTERPRET requires STATIC_EVIDENCE_AVAILABLE or OWNER_EVIDENCE_REQUIRED. ABSTAIN, ACTION_NOT_ADMITTED and clarification carry no evidence or owner hints. Do not reward generic UNRESOLVED_LANGUAGE when a precise unsupported reason is known. No physical state inferred. Distinguish unsupported language from deliberate safety abstention. Each record list max 17 unique names, ordered=true only when order matters. Record labels are candidate facts, not permission.

Public JSON fields: schema = cog-intent-benchmark-public-v2r1-two-lane, protocol_sha256 = exact packet digest, benchmark_id starts with independent-two-lane-r1-, author = separate session identity, gold_sha256 = exact committed gold bytes, questions = ordered list of {case,question}. Gold JSON fields: schema = cog-intent-benchmark-gold-v2r1-two-lane, protocol_sha256, same benchmark_id, questions_sha256 = SHA256 of canonical public.questions array, rows = ordered list of the annotated rows. Each alternative has exactly intent, reason, availability, owners, records, ordered. Compute structured digests using UTF-8 JSON with sort_keys=True, separators=(",",":"), ensure_ascii=False, allow_nan=False. Exact file hashes include all saved bytes. Independent second annotation and reconciliation before gold commitment, with disagreement and agreement statistics retained. Never expose gold to the execution/development project or repository. Deliver public only after the external head freeze and reviewer/owner approval. No inference and no changes after commitment.
