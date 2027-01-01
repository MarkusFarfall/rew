"""Compile specialist cards and resolve only the requested phase."""
import json
from pathlib import Path
PHASES=("inspect","build","finish","verify")
STAGES=[1,2,1,2,1,2,1,1,2,2,1,2,2,1,3,0,2,1,2,1,2,1,1,1,1,1,1,1,1,1,3,2,1]
DEPEND={
"blender-texture-baking":["blender-retopology-uv"],
"blender-sprite-sheet":["blender-animation"],
"blender-loop-motion":["blender-animation"],
"blender-to-unity":["blender-export-pipelines"],
"blender-facial-shapekeys":["blender-modeler"],
"geometry-nodes-python":["blender-geometry-nodes"],
"unity-abilities":["unity-combat-system"],
"unity-boss":["unity-combat-system"],
"unity-platformer":["unity-physics-2d"],
"unity-checkpoints":["unity-savegame"],
"unity-quests":["unity-objectives"],
"unity-rebind":["unity-gamepad"],
"unity-hdrp":["unity-rendering"],
"unity-urp":["unity-rendering"],
"unity-navmesh":["unity-worldbuilding"],
"unity-sprite-motion":["unity-animation"],
"unity-ios":["unity-touch"],"unity-android":["unity-touch"]}
def compile_cards(root,files,routes,checks):
    index={}
    tips=iter((root/"specialties.txt").read_text("utf8").strip().splitlines())
    for i,(r,check) in enumerate(zip(routes,checks,strict=True)):
        for skill in r["skills"]:
            folder="unity-mcp" if skill=="unity-mcp-orchestrator" else skill
            if r["engine"]=="babylon":
                files[f"skills/{skill}/SKILL.md"]=files["BABYLON.md"]+b"\nSee references/babylonjs.md for optional browser examples. Never bootstrap a second engine in Editor.\n"
            path=next(k for k in files if k.endswith("/"+folder+"/SKILL.md"))
            raw=files[path]
            tip=next(tips)
            phase=r["phase"] if r["engine"]=="babylon" else PHASES[STAGES[i]]
            if skill in ("unity-mcp-orchestrator","unity-agent-workflow","unity-scene-hierarchy","blender-boards","unity-visual-first"):phase="inspect"
            if skill in ("unity-tags-layers","blender-gaussian-splats","blender-retopology-uv"):phase="build"
            card=dict(group=i,engine=r["engine"],phase=phase,tip=tip,check=check,requires=DEPEND.get(skill,[]))
            index[skill]=card
            files[path.replace("SKILL.md","REFERENCE.md")]=raw
            needs=", ".join(card["requires"]) or "none"
            files[path]=f"---\nname: {skill}\ndescription: {r['title']} / {phase}\n---\n{tip}\n\nCheck prerequisite state before work: {needs}.\n\nVerify: {check}\n".encode()
    assert next(tips,None) is None and len(set(v["tip"] for v in index.values()))==len(index)
    # Web cards are authored for Studio's scoped bridge and shipped offline.
    guides={g["id"]:g for g in json.loads((root/"src/webGuides.json").read_text("utf8"))}
    for skill,entry in json.loads((root/"src/webSkills.json").read_text("utf8")).items():
        index[skill]=dict(group=len(routes),engine="web",requires=[],**entry)
        title=entry["tip"]
        check=entry["check"]
        source=entry["source"]
        files[f"skills/{skill}/SKILL.md"]=f"---\nname: {skill}\ndescription: Studio Web / {skill}\n---\n{title}\n\nVerify: {check}\n\nReference: {source}\n".encode()
        files[f"skills/{skill}/REFERENCE.md"]=f"See WEB.md for local commands and permissions.\n\nFurther reading: {source}\n".encode()
        if skill in guides:
            g=guides[skill]
            files[f"skills/{skill}/SKILL.md"]=f"---\nname: {skill}\ndescription: {g['title']}. {title}\n---\n{title}\n\nVerify: {check}\n\nSee REFERENCE.md for the scenario and sources.\n".encode()
            files[f"skills/{skill}/REFERENCE.md"]=f"# {g['title']}\n\n{g['example']}\n\n{g['work']}\n\n{g['check']}\n\nSee WEB.md for permissions.\n\n{source}\n\n{entry['reading']}\n".encode()
    files["cards.json"]=json.dumps(index,ensure_ascii=False).encode()
    files["playbook.py"]=(root/"playbook.py").read_bytes().replace(b"\r\n",b"\n")
    (root/"SKILLS_2.md").write_text("# Skills 2.0\n\n| ID | Stage | Prerequisite | Procedure |\n|---|---|---|---|\n"+"".join(f"| {k} | {v['phase']} | {', '.join(v['requires'])} | {v['tip']} |\n" for k,v in index.items()),encoding="utf8")
def stage(args):
    cards=json.loads(Path(__file__).with_name("cards.json").read_text("utf8"))
    if len(args)<2 or args[0] not in PHASES: raise ValueError("stage inspect|build|finish|verify skill ...")
    wanted=list(dict.fromkeys(args[1:]))
    if set(wanted)-cards.keys():raise ValueError("Unknown skill. Check skills --json")
    if {"unity-urp","unity-hdrp"}<=set(wanted):raise ValueError("Inspect active pipeline and choose URP or HDRP")
    seen=set()
    def emit(k):
        if k in seen:return
        seen.add(k)
        c=cards[k]
        for dep in c["requires"]:emit(dep)
        if args[0]==c["phase"]:print(k, c["tip"])
    for k in wanted:emit(k)
    if args[0]=="verify":
        for check in dict.fromkeys(cards[k]["check"] for k in sorted(seen)):print("-",check)

