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

CATALOG = "34333cf32c5a6470a42d0f8d4983a4be5a85805ad1da1654376ceabcd41a1c8f"
LEARNSET = "c30729fbd6a433363b9f0a946865efa0f5a5813796c7d3b128f47ee0621716c7"


def native_roster():
    pool = catalog.data(experimental=True)
    supplemental = set(map(int, terms.supplement()["pets"]))
    if supplemental != {4982} or not supplemental <= pool.keys():
        raise ValueError("review supplemental species before changing the native roster")
    return pool


CHOICES = "36f6e73d127829ecf1bb3e2ba05ed84af1fdd0e8cdaece36eb5b65aecd20bbef"


def choices():
    table = {str(uid): [[s["id"] for s in row["souls"]],
                        *[sorted(m["id"] for m in row["skills"] if catalog.skill(uid, m["id"], experimental=True).fifth == fifth)
                          for fifth in (False, True)]] for uid, row in native_roster().items()}
    return json.dumps(table, sort_keys=True, separators=(",", ":")).encode("ascii")


def defaults() -> bytes:
    effects = terms.references()["skills"]
    roster = []
    for uid in sorted(native_roster()):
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
    # The 4c7b35c4 checkout predates the new mark and all 17 skills.
    # Use the pinned numeric SeerAPI rows. Diagnostic prose is optional.
    extra = terms.supplement()
    for sid, rows in extra["effects"].items():
        skills[int(sid)] = {"skill_effect": [
            {"effect": {"id": eid}, "args": args, "info": ""} for eid, args in rows
        ]}
    for icon, (eid, args) in extra["souls"].items():
        marks[int(icon)] = {"effect": {"effect": {"id": eid}, "effect_args": args}, "desc": ""}
    result = []
    for uid, pet in sorted(native_roster().items()):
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--choices", action="store_true", help="export owner, icon and skill slot whitelist")
    mode.add_argument("--seerapi", type=Path, help="export optional diagnostic inputs instead")
    args = parser.parse_args()
    if state.CURRENT_RULES not in (13, 14, 15, 16) or len(native_roster()) != 242:
        raise SystemExit("expected Python rules 13–16 and the 242-species catalog")
    if args.choices:
        data, expected = choices(), CHOICES
    elif args.seerapi:
        data, expected = learnset(args.seerapi.resolve(strict=True)), LEARNSET
    else:
        data, expected = defaults(), CATALOG
    if sha256(data).hexdigest() != expected:
        raise SystemExit("catalog differs from the pinned revision")
    if args.output.exists() and args.output.read_bytes() != data:
        raise SystemExit("existing output differs, use a fresh build directory")
    if not args.output.exists():
        args.output.write_bytes(data)
    print(f"242 native roster entries, SHA-256 {expected}")
