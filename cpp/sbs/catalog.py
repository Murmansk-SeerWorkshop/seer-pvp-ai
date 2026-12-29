"""Export the pinned public roster for the offline C++ referee."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pvp import catalog, state, terms

CATALOG = "e843ab70ce556ebe3ff1b1f467c7a3d2a866944e90823adcca54c86869409b67"
LEARNSET = "ba6d41bd69fa8f22155e4bf632271d828bc37389ab879a3a1a198324bc25ce90"


def defaults() -> bytes:
    effects = terms.references()["skills"]
    roster = []
    for uid in sorted(catalog.data(experimental=True)):
        unit = state.Unit(uid, 0, 0, experimental=True)
        # The C++ engine will run battle-start soul effects. Never apply them twice.
        panel = catalog.stats(uid, advanced=unit.advanced, experimental=True)
        roster.append({
            "id": uid, "advanced": unit.advanced, "eid": unit.soul_eid,
            "stats": [panel[key] for key in ("atk", "spa", "def", "spd", "spe", "hp")],
            "moves": [{"id": sid, "effects": effects.get(str(sid), []), "pp": skill.pp,
                       "power": skill.power, "priority": skill.priority}
                      for sid, skill in unit.skills.items()],
        })
    return json.dumps(roster, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("ascii")


def records(root: Path, kind: str) -> dict[int, dict]:
    table = {}
    for shard in sorted((root / "data/v1/sharded_data" / kind / "id/shards").glob("*.json")):
        if not shard.resolve().is_relative_to(root):
            raise ValueError("unexpected shard path")
        for key, value in json.loads(shard.read_text(encoding="utf-8-sig")).items():
            if not key.isdecimal() or not isinstance(value, dict):
                continue
            index = int(key)
            if index in table or value["id"] != index:
                raise ValueError(f"invalid {kind} ID {key}")
            table[index] = value
    if not table:
        raise ValueError(f"missing {kind} shards in the SeerAPI checkout")
    return table


def learnset(root: Path) -> bytes:
    """Optional test inputs. This mapping never changes the referee's loadouts."""
    skills, marks = records(root, "skill"), records(root, "soulmark")
    result = []
    for uid, pet in sorted(catalog.data(experimental=True).items()):
        moves, souls = [], []
        for skill in pet["skills"]:
            effects = skills[skill["id"]].get("skill_effect") or []
            moves.append({
                "id": skill["id"], "name": skill["name"], "fifth": skill.get("fifth"),
                "kind": skill["kind"], "power": skill.get("power"),
                "effects": [[item["effect"]["id"], item["args"], item["info"]] for item in effects],
            })
        for mark in pet["souls"]:
            raw = marks[mark["id"]]
            effect = raw["effect"]
            souls.append({"id": mark["id"], "eid": effect["effect"]["id"],
                          "args": effect["effect_args"], "desc": raw["desc"]})
        result.append({"id": uid, "name": pet["name"], "moves": moves, "souls": souls})
    return json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seerapi", type=Path, help="export optional diagnostic inputs instead")
    args = parser.parse_args()
    if state.CURRENT_RULES not in (13, 14) or len(catalog.data(experimental=True)) != 241:
        raise SystemExit("expected Python rule 13 or 14 and the 241-species catalog")
    if args.seerapi:
        data, expected = learnset(args.seerapi.resolve(strict=True)), LEARNSET
    else:
        data, expected = defaults(), CATALOG
    if sha256(data).hexdigest() != expected:
        raise SystemExit("catalog differs from the pinned revision")
    if args.output.exists() and args.output.read_bytes() != data:
        raise SystemExit("existing output differs, use a fresh build directory")
    if not args.output.exists():
        args.output.write_bytes(data)
    print(f"241 roster entries, SHA-256 {expected}")
