"""Cast characters AFTER the run: score everyone on how good their story was, pick a diverse 8.

python cast.py --run ../runs/v8 [--n 8]  ->  <run>/cast.json
Then re-run the same seed with --cast <run>/cast.json: identical story, full decision logs for the cast.
"""
import argparse, collections, json, os
import numpy as np

F_NAMES = ["Dana", "Tessa", "Ruth", "Maya", "Nora", "Grace", "Iris", "Lena", "June", "Priya", "Ada", "Hazel", "Rosa",
           "Clara", "Mae", "Elena", "Joy", "Kira", "Lucia", "Wren"]
M_NAMES = ["Vince", "Cole", "Eli", "Marcus", "Owen", "Hank", "Walt", "Luis", "Ben", "Sam", "Theo", "Jonah", "Gus",
           "Amos", "Felix", "Reid", "Omar", "Dev", "Silas", "Wade"]
LAST = ["Reyes", "Madsen", "Park", "Hollis", "Lund", "Bell", "Okafor", "Nair", "Kowalski", "Brandt", "Ortiz", "Shaw",
        "Pruitt", "Dawes", "Moreno", "Kessler", "Whitfield", "Ochoa", "Lindqvist", "Bauer"]
JOB = {"nurse": "nurse", "doctor": "doctor", "police": "sheriff's deputy", "soldier": "National Guard", "hunter": "hunter",
       "veteran": "veteran", "farmer": "farmer", "teacher": "teacher", "mechanic": "mechanic", "construction": "builder",
       "chef": "cook", "clerk": "store clerk", "office": "office worker", "student": "student", "child": "child",
       "retiree": "retired", "unemployed": "out of work", "trucker": "truck driver", "bartender": "bartender",
       "firefighter": "firefighter", "patient": "hospital patient"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--n", type=int, default=8)
    a = ap.parse_args()
    O = json.load(open(os.path.join(a.run, "outcomes.json")))
    P = json.load(open(os.path.join(a.run, "people_all.json")))
    n, T = len(P), O["t_end"]
    died = np.array(O["died_tick"]); bitten = np.array(O["bitten_tick"]); state = np.array(O["state"])
    life = np.where(died >= 0, died, T) / max(1, T)                    # share of the run they were alive
    mentions = collections.Counter()
    amputated = set()
    for line in open(os.path.join(a.run, "events.jsonl")):
        e = json.loads(line)
        if "id" in e:
            mentions[e["id"]] += 1
            if e["kind"] == "amputation":
                amputated.add(e["id"])
    score = np.zeros(n)
    why = [[] for _ in range(n)]
    for i in range(n):
        p = P[i]
        s = 3.0 * life[i] + 0.6 * min(O["close_calls"][i], 6) + 0.25 * min(O["kills"][i], 12) + 0.3 * min(mentions[i], 20)
        if i in amputated:
            s += 3; why[i].append("survived a bite by losing a limb")
        if bitten[i] >= 0 and died[i] >= 0 and life[i] > 0.4:
            s += 2; why[i].append("held out a long time, then turned")
        if state[i] <= 1 and life[i] >= 0.999:
            why[i].append("alive at the end")
        if p.get("prepper"):
            s += 2; why[i].append("prepper")
        if p["prof"] == "soldier":
            s += 0.5
        if O["east"][i] and state[i] <= 1:
            s += 1; why[i].append("made it across the river")
        if O["close_calls"][i] >= 3:
            why[i].append(f"{O['close_calls'][i]} close calls")
        if O["kills"][i] >= 5:
            why[i].append(f"{O['kills'][i]} kills")
        score[i] = s
    # Greedy pick with diversity: no job twice, at most 3 of a sex, one child/teen and one elder if any qualify.
    order = np.argsort(-score)
    picked, jobs, sexes = [], collections.Counter(), collections.Counter()
    want_young = want_old = True
    for i in order:
        p = P[int(i)]
        if state[int(i)] == 4:                       # never arrived in Greywater
            continue
        if jobs[p["prof"]] >= 1 or sexes[p["sex"]] >= (a.n + 1) // 2 + 1:
            continue
        young, old = p["years"] < 18, p["years"] >= 65
        slots_left = a.n - len(picked)
        if slots_left <= 2 and want_young and not young and not old and want_old:
            continue
        picked.append(int(i)); jobs[p["prof"]] += 1; sexes[p["sex"]] += 1
        want_young &= not young; want_old &= not old
        if len(picked) == a.n:
            break
    rng = np.random.default_rng(len(P))
    fn, mn, ln = list(F_NAMES), list(M_NAMES), list(LAST)
    rng.shuffle(fn); rng.shuffle(mn); rng.shuffle(ln)
    cast = {}
    for k, i in enumerate(picked):
        p = P[i]
        first = (fn if p["sex"] == 0 else mn).pop()
        name = f"{first} {ln.pop()}"
        role = f"{p['years']}, {'prepper, ' if p.get('prepper') else ''}{JOB.get(p['prof'], p['prof'])}"
        cast[str(i)] = {"name": name, "role": role, "score": round(float(score[i]), 2), "why": why[i]}
    json.dump(cast, open(os.path.join(a.run, "cast.json"), "w"), indent=1)
    for k, v in cast.items():
        print(f"{v['name']:18s} {v['role']:32s} score {v['score']:5.1f}  {'; '.join(v['why'])}")


if __name__ == "__main__":
    main()
