"""Exercise the real JSONL binary from outside its working directory."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

LEFT = [4950, 3022, 3414, 4676, 3056, 4762]
RIGHT = [4422, 2987, 3022, 4677, 5000, 3740]
START = dict(op="reset", seed=991, limit=50, teams=[LEFT, RIGHT])
WAIT = dict(type="wait", slot=0)
SKILL = dict(type="skill", slot=0)
SKIP = dict(op="step", actions=[WAIT, WAIT])
CAST = dict(op="step", actions=[SKILL, SKILL])
SWITCH = dict(op="step", actions=[dict(type="switch", slot=1)] * 2, switch_first=0)
ITEMS = [dict(type="item", slot=i) for i in range(4)]
EMPTY = dict.fromkeys(("300701", "300749", "300750", "300751"), 0)


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def check(exe):
    requests = []
    checks = []

    def ask(request, test=lambda reply: reply["ok"]):
        line = request if isinstance(request, bytes) else json.dumps(request).encode("ascii")
        requests.append(line)
        checks.append(test)

    def reject(request):
        ask(request, lambda r: r.get("ok") is False and bool(r.get("error")))

    ask({"op": "info"}, lambda r: r == {"ok": True, "protocol": 1, "backend": "astra-sbs"})
    ask({"op": "catalog"}, lambda r: r["ok"] and not r["reasons"] and len(set(r["eligible"])) == 242 and 4982 in r["eligible"] and 12 not in r["eligible"])
    reject(CAST)
    ask(START)
    reject(dict(START, teams=[LEFT, [RIGHT[0]] * 6]))
    reject(dict(START, teams=[[12, *LEFT[1:]], RIGHT]))
    reject(dict(START, teams=[LEFT, [*RIGHT[:-1], 12]]))
    reject(dict(START, seed=-1))
    reject(dict(START, limit=51))
    reject(dict(START, teams=[[999999, *LEFT[1:]], RIGHT]))
    reject(b'{"op":"step","op":"info"}')
    reject(b'{"op":"info"}\x00')
    reject(b" " * 17000)
    reject(dict(CAST, switch_first=1))
    reject(dict(CAST, actions=[SKILL, dict(type="skill", slot=99)]))
    # 3022 receives the team bonus before its 20% HP soul increase.
    ordinary = [[2987, 3056, 3414, 4676, 3022, 4677]] * 2
    for bad in (None, [], [{}, {}, {}], [True, {}], [dict(suit=448), {}],
                [dict(suit=447.0), {}], [dict(title=True), {}],
                [dict(suit=2**32 + 447), {}], [dict(title=-1), {}],
                [dict(titles=494), {}]):
        reject(dict(START, equipment=bad))
    ask(dict(START, teams=ordinary, equipment=[dict(suit=447, title=494), {}]),
        lambda r: r["ok"] and [a-b for a, b in zip(*r["max_hp"])] == [100]*4 + [120, 100])
    ask(dict(START, teams=ordinary, equipment=[{}, dict(suit=446, title=572)]),
        lambda r: r["ok"] and [b-a for a, b in zip(*r["max_hp"])] == [155]*4 + [186, 155])
    ask(dict(START, teams=ordinary),
        lambda r: r["ok"] and r["max_hp"][0] == r["max_hp"][1])
    ask(START)
    first = len(requests)
    ask(CAST, lambda r: r["ok"] and r["turn"] == 2 and [row[0] for row in r["pp"]] == [19, 6])
    ask(START)
    ask(CAST)
    ask(START)
    ask(SWITCH, lambda r: r["ok"] and r["entry_targets"] == [[0, 1, 1], [1, 1, 1]])
    ask(dict(START, limit=1))
    ask(SKIP, lambda r: r["phase"] == "done" and r["winner"] is None and r["legal"] == [[], []])
    reject(SKIP)

    fifth = dict(type="skill", slot=4)
    ask(dict(START, teams=[[2724, *LEFT[1:]], [2724, *RIGHT[1:]]]),
        lambda r: all([a["slot"] for a in options if a["type"] == "skill"] == list(range(4))
                      for options in r["legal"]))
    reject(dict(CAST, actions=[fifth, WAIT]))
    reject(dict(CAST, actions=[WAIT, fifth]))
    ask(SKIP, lambda r: r["ok"] and r["turn"] == 2)
    for uid in (3711, 4661):
        ask(dict(START, teams=[[uid, *LEFT[1:]], RIGHT]),
            lambda r: fifth in r["legal"][0] and r["pp"][0][4] == 0)
        ask(dict(CAST, actions=[fifth, WAIT]))
    ask(dict(START, teams=[[4661, *LEFT[1:]], RIGHT]),
        lambda r: r["hp"][0][0] == r["max_hp"][0][0] == 160)

    # Fixed item slots on both sides even with sparse, differently ordered bags.
    stock = [{"300751": 1, "300701": 1}, {"300750": 2, "300749": 1}]
    ask(dict(START, inventory=stock, equipment=[{}, {}]),
        lambda r: r["inventory"] == [EMPTY | bag for bag in stock]
        and [[a for a in moves if a["type"] == "item"] for moves in r["legal"]]
        == [[ITEMS[0], ITEMS[3]], [ITEMS[1], ITEMS[2]]])
    for bad in (None, {}, [], [{}], [{}, {}, {}], [[], {}], [{}, None], [{"300750": True}, {}],
                [{}, {"300701": 1.0}], [{"300701": -1}, {}], [{"300701": 100}, {}],
                [{}, {"300751": 6}], [{"0300750": 2}, {}], [{"300011": 1}, {}]):
        reject(dict(START, inventory=bad))
    reject(dict(START, inventory=stock, extra=0))
    reject(json.dumps(dict(START, inventory=stock)).replace('"300751": 1', '"300751": 1, "300751": 2').encode())
    reject(dict(CAST, actions=[ITEMS[0], ITEMS[0]]))
    reject(dict(CAST, actions=[ITEMS[3], dict(type="item", slot=4)]))
    ask(CAST, lambda r: r["turn"] == 2 and r["inventory"] == [EMPTY | bag for bag in stock])
    ask(dict(CAST, actions=[ITEMS[0], ITEMS[2]]),
        lambda r: r["turn"] == 3 and [row[0] for row in r["pp"]] == [20, 7]
        and r["inventory"] == [EMPTY | {"300751": 1}, EMPTY | {"300749": 1, "300750": 1}]
        and ITEMS[0] not in r["legal"][0] and ITEMS[3] in r["legal"][0])
    reject(dict(CAST, actions=[ITEMS[0], ITEMS[1]]))
    ask(dict(CAST, actions=[ITEMS[3], ITEMS[1]]),
        lambda r: r["inventory"] == [EMPTY, EMPTY | {"300750": 1}])
    ask(dict(START, inventory=[{"300701": 99}, {"300749": 5, "300750": 5, "300751": 5}]))
    ask(dict(START, inventory=[{}, {"300749": 0}]),
        lambda r: r["inventory"] == [EMPTY, EMPTY] and
        not any(a["type"] == "item" for menu in r["legal"] for a in menu))
    ask(START, lambda r: "inventory" not in r)
    reject(dict(CAST, actions=[ITEMS[0], WAIT]))

    # A switch lock does not prevent using medicine. Compare identical turns
    # with a single item in each possible slot to catch sparse-stock misrouting.
    locked = [[2987, *LEFT[:5]], [4503, *RIGHT[:5]]]
    for slot, (item, healing) in enumerate(zip(EMPTY, (150, 170, 0, 330))):
        ask(dict(START, teams=locked, inventory=[{item: 1}, {}]))
        ask(dict(CAST, actions=[WAIT, SKILL]),
            lambda r, slot=slot: r["hp"][0][0] == 45 and ITEMS[slot] in r["legal"][0]
            and all(a["type"] != "switch" for a in r["legal"][0]))
        ask(dict(CAST, actions=[ITEMS[slot], WAIT]),
            lambda r, healing=healing: r["hp"][0][0] == 45 + healing and r["inventory"] == [EMPTY, EMPTY])

    # An item is committed before reveal, charged only during normal resolution.
    ask(dict(START, teams=[[4661, *LEFT[1:]], RIGHT], inventory=stock))
    ask(CAST, lambda r: r["phase"] == "replace" and ITEMS[2] in r["legal"][1]
        and all(a["type"] == "switch" for a in r["legal"][0]))
    reject(dict(CAST, actions=[ITEMS[0], None]))
    reject(dict(CAST, actions=[SWITCH["actions"][0], None]))
    reject(SWITCH)  # a blind voluntary switch and a forced entry are not a double switch
    ask(dict(CAST, actions=[SWITCH["actions"][0], ITEMS[2]]),
        lambda r: r["phase"] == "turn" and r["legal"][1] == [WAIT]
        and r["inventory"] == [EMPTY | bag for bag in stock] and ITEMS[3] in r["legal"][0])
    reject(CAST)
    ask(dict(CAST, actions=[SKILL, WAIT]), lambda r: r["inventory"][1]["300750"] == 1)
    # The two different commitments are indistinguishable to the new actor.
    ask(dict(START, teams=[[4661, *LEFT[1:]], RIGHT], inventory=stock))
    ask(CAST)
    ask(dict(CAST, actions=[SWITCH["actions"][0], SKILL]),
        lambda r: r["phase"] == "turn" and r["legal"][1] == [WAIT]
        and r["inventory"] == [EMPTY | bag for bag in stock] and SKILL in r["legal"][0])
    ask(SKIP, lambda r: r["phase"] in ("turn", "replace", "done") and r["ok"])
    ask(dict(START, inventory=stock, limit=1))
    ask(dict(CAST, actions=[ITEMS[3], ITEMS[1]]),
        lambda r: r["phase"] == "done" and r["legal"] == [[], []] and
        r["inventory"] == [EMPTY | {"300701": 1}, EMPTY | {"300750": 2}])

    # Text sessions keep the original six-slot protocol intact. A reserve
    # placeholder must not receive equipment HP, a move, a death or a vote.
    text = dict(op="text", teams=[[2724], [2987]], seed=9, limit=50, host=1,
                tie_break="host", turn_end_order="host")
    defense = dict(title=494, suit=447)
    ask(dict(text, equipment=[defense, defense]), lambda r: r["ok"] and r["alive"] == [1, 1]
        and r["max_hp"][0][0] == 505 and r["hp"][0][1:] == [0]*5
        and not any(a["type"] == "switch" for m in r["legal"] for a in m)
        and len(r["text"]["members"][0]) == 1 and r["text"]["host"] == 1)
    ask(dict(CAST, actions=[dict(type="skill", slot=2), WAIT]),
        lambda r: r["winner"] == 1 and r["phase"] == "done" and r["alive"] == [0, 1]
        and any(e["skill"] == 23976 for row in r["text"]["tape"] for e in row["events"]))
    for bad in ([], [12], [2987, 2987], [*LEFT, 2724], [dict(id=2724, soul=574)],
                [dict(id=2724, moves=[17226, 23977, 23976, 12011, 19103])],
                [dict(id=2724, moves=[17226, 23977, 23976, 23976])],
                [dict(id=2724, moves=[17226, 23977, 23976, 38707])],
                [dict(id=2724, stats=[1]*5)], [dict(id=2724, stats=[0]*6)],
                [dict(id=2724, trait=100000)], [dict(id=2724, override=True)]):
        reject(dict(text, teams=[bad, [2724]]))
    reject(dict(text, host=True))
    reject(dict(text, tie_break="none"))
    reject(dict(text, turn_end_order="random"))
    changed = dict(id=4982, stats=[176,356,306,306,296,1100], soul=2183,
                   moves=[38707,29553,29552,38696,38697], trait=1026,
                   resist=dict(damage=[0,35,35],control=[[0,55]],weak=[]))
    ask(dict(text,teams=[[changed], [dict(id=3716, soul=993)]]),
        lambda r: r["hp"][0][0]==1100 and r["text"]["members"][0][0]["skills"][0]==38707
        and r["text"]["members"][1][0]["eid"]==1292)
    # Older catalog rows describe fifth moves by role, not a boolean.
    bar = [38569,38566,29467,38567,38568]
    ask(dict(text, teams=[[dict(id=4950,moves=bar)],[2724]]),
        lambda r: r["text"]["members"][0][0]["skills"] == bar)
    reject(dict(text, teams=[[dict(id=4950, moves=bar[::-1])],[2724]]))
    # Standby recipients belong to the backpack, never the six battle slots.
    standby = [3378,3406,3407,3467,3516]
    king = dict(id=4004,moves=[38472,29412,27067,33992,38473])
    opening = dict(text,teams=[[king,2724],[4950]],host=0)
    for n in (4,5):
        ask(dict(opening,standby=[standby[:n],[]]),
            lambda r: r["alive"] == [2,1] and sum(a["type"]=="switch" for a in r["legal"][0]) == 1)
        ask(dict(CAST,actions=[SKILL,WAIT]),
            lambda r,n=n: r["hp"][0][0]==int(n==5) and r["phase"]==("turn" if n==5 else "replace"))
    for invalid in ([], [[4004],[]],[[2724],[]],[[3378,3378],[]],[[False],[]],
                    [[123456],[]],[[*standby,3529,3022],[]]):
        reject(dict(opening,standby=invalid))
    # The original protocol must continue to reject unexpected fields.
    reject(dict(START,standby=[[],[]]))
    # Two identical sides, manually force the room owner to win a speed tie.
    ask(dict(text,teams=[[2724],[2724]],limit=1))
    ask(CAST,lambda r: [e["actor"] for row in r["text"]["tape"] for e in row["events"]
                         if e["kind"]=="cast"] == [1,0] and r["text"]["capped"])
    # Blind commit while the opponent is still on the fainted slot.
    ask(dict(text,teams=[[2724, 4982],[2724]],inventory=stock))
    ask(dict(CAST,actions=[dict(type="skill",slot=2), WAIT]),
        lambda r:r["phase"]=="replace" and r["legal"][0]==[SWITCH["actions"][0]])
    ask(dict(CAST,actions=[SWITCH["actions"][0],ITEMS[2]]),
        lambda r:r["text"]["sealed"]==[False,True] and r["legal"][1]==[WAIT]
        and r["inventory"][1]["300750"]==2)
    ask(dict(CAST,actions=[SKILL, WAIT]),lambda r:r["inventory"][1]["300750"]==1)
    ask(START, lambda r:"text" not in r and r["legal"][0][0]==SKILL)

    with tempfile.TemporaryDirectory() as cwd:
        run = subprocess.run([exe], cwd=cwd, timeout=90, capture_output=True,
                             input=b"\n".join(requests) + b"\n")
    require(run.returncode == 0, run.stderr[-512:])
    results = [json.loads(line) for line in run.stdout.splitlines()]
    require(len(results) == len(requests), (len(results), len(requests)))
    for index, (test, reply) in enumerate(zip(checks, results)):
        require(test(reply), (index, requests[index][:100], reply))
    require(results[first] == results[first + 2], "invalid commands affected the next turn")
    print(f"Verified {len(results)} JSONL responses and 242 catalog entries")


def batch(exe, requests):
    result = subprocess.run([exe], input=b"".join(
        json.dumps(req).encode("ascii") + b"\n" for req in requests),
        capture_output=True, timeout=240)
    require(result.returncode == 0, result.stderr[-512:])
    replies = [json.loads(line) for line in result.stdout.splitlines()]
    require(len(replies) == len(requests), "lost response")
    for request, reply in zip(requests, replies):
        require(reply["ok"], (request, reply))
    return replies


def sweep(exe):
    """Put every ID in each lead slot and submit each legal opening skill."""
    ids = batch(exe, [dict(op="catalog")])[0]["eligible"]
    require(len(set(ids)) == 242, "incomplete catalog")
    starts = []
    for uid in ids:
        for side in (0, 1):
            teams = [LEFT, RIGHT]
            teams[side] = [uid, *[x for x in teams[side] if x != uid][:5]]
            starts.append(dict(START, teams=teams))

    tape = []
    for index, (request, state) in enumerate(zip(starts, batch(exe, starts))):
        side = index % 2
        # Soul 1061 can expel the opposing lead before the first menu. In
        # these lineups seed 991 sends it to slot 5 from either starting seat.
        uid = request["teams"][side][0]
        target = 5 if uid == 3788 else 0
        require(state["active"][side] == 0 and state["active"][1 - side] == target,
                (request, state["active"]))
        require(WAIT in state["legal"][1 - side], request)
        for move in state["legal"][side]:
            if move["type"] == "skill":
                pair = [WAIT, WAIT]
                pair[side] = move
                tape.extend((request, dict(op="step", actions=pair)))
    require(len(tape) == 2 * 2414, f"unexpected number of openings {len(tape) // 2}")
    after = batch(exe, tape)[1::2]
    for state in after:
        require(state["phase"] in {"turn", "replace", "done"}, state)
        require(len(state["alive"]) == 2 and all(0 <= n <= 6 for n in state["alive"]), state)
    print(f"{len(starts)} openings, {len(after)} legal first moves")



def text_sweep(exe):
    """Exercise the public display bridge and re-run each 6v6 using plain reset."""
    from random import Random
    # CTest uses isolated Python. Import this checkout, independent of the caller's cwd.
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from pvp import catalog, native, text_session

    ids = sorted(catalog.data(experimental=True))
    require(len(ids) == 242 and 4982 in ids and 12 not in ids, "unexpected text pool")
    worker = native.Worker(exe)
    try:
        for size in (1, 6):
            rng = Random(7187)
            requests, expected = [], []
            decisions = 0
            for i, uid in enumerate(ids):
                teams = []
                for lead in (uid, ids[(i + 37) % len(ids)]):
                    teams.append([lead] + rng.sample([q for q in ids if q != lead], size - 1))
                seed = i + 133
                cfg, start = native.prepare(dict(left=teams[0], right=teams[1],
                                                  experimental=True, seed=seed))
                row = worker.ask(start)
                battle = text_session.NativeBattle(cfg, start, row)
                if size == 6:
                    requests.append(dict(START, seed=seed, teams=teams))
                    expected.append({k: v for k, v in row.items() if k != "text"})
                for _ in range(120):
                    if battle.done:
                        break
                    commands = []
                    for side in (0, 1):
                        options = battle.actions(side)
                        require(options and all(0 <= int(a[7:]) < size for a in options
                                                if str(a).startswith("switch:")), (uid, options))
                        skills = [a for a in options if type(a) is int]
                        commands.append(rng.choice((skills or options) if rng.random() < .9 else options))
                    packet = battle.packet(commands, None)
                    row = worker.ask(packet)
                    battle.accept(row)
                    if size == 6:
                        requests.append(packet)
                        expected.append({k: v for k, v in row.items() if k != "text"})
                    decisions += 1
                require(battle.done, ("failed to finish", size, uid, seed))
            if size == 6:
                for i, (plain, rich) in enumerate(zip(batch(exe, requests), expected, strict=True)):
                    require(plain == rich, ("inconsistent decisions", i, requests[i], plain, rich))
            print(f"{len(ids)} text games, {size}v{size}, {decisions} decisions, "
                  f"{len(expected)} reset comparisons")
    finally:
        worker.close()


if __name__ == "__main__":
    exe = Path(sys.argv[1]).resolve(strict=True)
    if sys.argv[2:] == ["--sweep"]:
        sweep(exe)
    elif sys.argv[2:] == ["--text-sweep"]:
        text_sweep(exe)
    else:
        check(exe)
