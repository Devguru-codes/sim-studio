"""The director's narration must read like a person wrote it: no placeholder names, no "29.0 hours",
no "1 days", and no line heard twice. Runs on a tiny hand-made run in under a second.

python -I test_director.py
"""
import json, os, re, subprocess, sys, tempfile

run = tempfile.mkdtemp()
dump = lambda name, obj: json.dump(obj, open(os.path.join(run, name), "w"))
dump("plan.json", {"w": 1000, "h": 540, "buildings": [{"id": 0, "kind": "bunker", "name": "", "x": 0, "y": 0, "w": 10, "h": 10},
                                                      {"id": 1, "kind": "house", "name": "", "x": 400, "y": 300, "w": 10, "h": 10}]})
dump("people.json", {"5": {"name": "Hank Pruitt", "role": "prepper"}})
dump("people_all.json", [{"sex": i % 2} for i in range(10)])
open(os.path.join(run, "stats.csv"), "w").write("tick,day,hour,human,infected\n0,1,0.000,10,0\n")
ev = [  # two unnamed people refused at bunkers far apart, a named bite, two car alarms, all on day 1
    {"tick": 100, "day": 1, "time": "00:03", "kind": "refused_entry", "id": 3, "x": 5, "y": 5},
    {"tick": 9000, "day": 1, "time": "05:00", "kind": "refused_entry", "id": 4, "x": 405, "y": 305},
    {"tick": 3000, "day": 1, "time": "01:40", "kind": "bitten", "id": 5, "x": 405, "y": 305, "site": "hand", "turns_in_h": 29.0},
    {"tick": 5000, "day": 1, "time": "02:46", "kind": "car_alarm", "x": 200, "y": 200},
    {"tick": 7000, "day": 1, "time": "03:53", "kind": "car_alarm", "x": 700, "y": 100},
]
open(os.path.join(run, "events.jsonl"), "w").write("".join(json.dumps(e) + "\n" for e in sorted(ev, key=lambda e: e["tick"])))
subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "director.py"), "--run", run,
                "--minutes", "3"], check=True, capture_output=True)
shots = json.load(open(os.path.join(run, "episode", "shots.json")))["shots"]
lines = [s["narration"] for s in shots if s.get("narration") and not s.get("cold_open") and s.get("kind") not in ("setup", "outro")]
hook, outro = shots[0]["narration"], shots[-1]["narration"]
assert hook.startswith("You "), f"the cold open should carry the hook: {hook}"
assert "did not make it" not in outro and "still alive" in outro, f"the payoff claims what it can't know: {outro}"
assert any(s.get("kind") == "setup" for s in shots), "no setup shot"
text = " ".join(lines + [s.get("title", "") for s in shots])
assert "Someone" not in text, text
assert not re.search(r"\b\d+\.\d+ hours", text), text
assert "1 days" not in text, text
assert len(lines) == len(set(lines)), f"a line is narrated twice: {lines}"
assert sum("car" in l for l in lines) == 1 and sum("bangs on the steel door" in l for l in lines) == 1, f"a template is used twice: {lines}"
assert "1 people" not in text, text
assert "He has about 29 hours left." in text, text
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from director import first_name, outbreak_stage, singular  # noqa: E402
assert first_name("Sgt. Maya Ortiz") == "Maya" and first_name("Vince Madsen") == "Vince" and first_name("Cher") == "Cher"
assert singular("The bite was found. When A man turns, 1 people watch. 1 person runs, 1 metres away.") == (
    "The bite was found. When a man turns, 1 person watches. One person runs, 1 metre away.")
assert [outbreak_stage(*x, 1000) for x in [(900, 50, 10, 950), (400, 100, 500, 900), (50, 5, 900, 300), (50, 5, 900, 51),
        (300, 1, 20, 400), (0, 0, 900, 10)]] == ["SPREADING", "CRITICAL", "COLLAPSED", "HOLDING OUT", "CONTAINED", "WIPED OUT"]
print(f"director: {len(lines)} narration lines, no placeholders, no repeats; stages ok")
