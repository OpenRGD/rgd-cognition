"""Test-only producer: actual RGD Profile authoring/export with pinned Core.

Run in the separate authoring environment, never the Cognition runtime.
"""
import json
from pathlib import Path
import sys
import tempfile

from openrgd.core.utils import strip_jsonc
from rgd_profile.core_adapter import CoreAdapter
from rgd_profile.workspace import (
    Workspace, read_directory, read_archive, materialize, SOCIAL, KERNEL, ORCHESTRA,
)

ASP = "spec/04_volition/aspirations.jsonc"


def require(condition):
    if not condition:
        raise SystemExit("C2_AUTHORING_FIXTURE_FAILED")


def export(core, files, out, public_name):
    workspace = Workspace(core)
    initial = workspace.open(files)
    require(initial["diagnostic"]["verified"] is True)
    base = initial["base"]
    draft = workspace.propose(base, {"public_name": public_name,
                                     "task_success_weight_float": 0.75,
                                     "divergent_thinking_weight_float": 0.65})
    require(len(draft["pending"]) == 3)
    saved = workspace.confirm(base, draft["proposal"])
    require(saved["saved"]["verified"] is True and workspace.files == files)
    revision = read_archive(workspace.export(base))
    require(revision[KERNEL] == files[KERNEL])
    require({p for p in revision if revision[p] != files[p]} == {SOCIAL, ORCHESTRA, "spec/manifest.jsonc"})
    materialize(revision, out)
    root = saved["saved"]["integrity"]["payload"]["computed"]
    require(core.inspect(out)["verified"] is True)
    return root


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=False, exist_ok=False)
    core = CoreAdapter()
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        seed = read_directory(core.init(path, "c2-reference"))
        roots = {"unselected": export(core, seed, out / "unselected", "Unselected synthetic persona")}
        # A separate, disposable owner-reviewed selection fixture. This is not
        # a new editor feature and never modifies a reference or robot source.
        selected = path / "selected"
        materialize(seed, selected)
        kernel_path = selected / KERNEL
        kernel = json.loads(strip_jsonc(kernel_path.read_text()), strict=False)
        order = kernel["module_loading_order_list"]
        for ref in (SOCIAL.removeprefix("spec/"), ASP.removeprefix("spec/")):
            require(ref not in order)
            order.append(ref)
        kernel_path.write_text(json.dumps(kernel, indent=2) + "\n", encoding="utf-8")
        (selected / SOCIAL).write_text(json.dumps({
            "persona_group": {"public_name_str": "Fixture initial", "primary_role_str": "RESEARCH_ASSISTANT",
                              "preferred_pronoun_str": "IT", "private_note_str": "WITHHOLD_PRIVATE_FIXTURE"},
            "private_mapping": "WITHHOLD_PRIVATE_FIXTURE",
        }), encoding="utf-8")
        (selected / ASP).write_text(json.dumps({
            "core_aspirations_list": [{"aspiration_id_str": "A1_FIXTURE_LEARNING",
                                       "aspiration_description_str": "WITHHOLD_PRIVATE_FIXTURE"}],
            "learning_goals_map": {"private": {"current_progress_pct_float": 0.9}},
        }), encoding="utf-8")
        core.reseal(selected)
        roots["selected"] = export(core, read_directory(selected), out / "selected", "C2 Research Fixture")
    (out / "roots.json").write_text(json.dumps(roots, sort_keys=True) + "\n")
    print("C2_PROFILE_EXPORT_FIXTURES_PASS")


if __name__ == "__main__":
    main()
