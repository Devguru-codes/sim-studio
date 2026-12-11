"""Shot director: turns a finished run into a shot list -- cold open, title, day cards, and a camera
on every beat worth seeing (first turn, alarms, bites, breaches, preppers, bridges, deaths, the
cast's decisions), each with a caption and a narration line written from the logged facts.

python director.py --run ../runs/v8 [--minutes 6]  ->  <run>/episode/shots.json
"""
import argparse, collections, json, math, os, re

TPM, TPD = 30, 30 * 60 * 24          # ticks per minute / day (DT = 2 s)

# kind -> (priority, interior shot?, caption template, narration template)
BEATS = {
    "first_turn": (14, True, "Patient zero", "It starts in {place}. {name}, a vet tech, came into the ER last night with a dog bite. At {time}, {who} stops breathing. Then {who} sits up."),
    "first_witnessed_bite": (9, True, "The first bite", "{n} people watch it happen. Nobody understands yet what they've seen."),
    "alarm": (7, False, "The alarm", "Someone pulls the fire alarm. The bells ring out across the street, and the dead can hear them for blocks."),
    "sirens": (6, False, "Sirens", "Two minutes later the sirens come. Every patrol car in Greywater, lights on, loud. It is the worst thing they could do."),
    "prepper_went_below": (8, False, "The bunker", "{who} has been waiting years for this night. At the first siren, the hatch closes."),
    "refused_entry": (8, False, "Refused", "{who} bangs on the steel door of a neighbour's bunker. It stays shut."),
    "church_bell": (8, False, "Noon", "At noon the church bell rings, as it has every day for a hundred years. Every corpse in town turns toward it."),
    "emergency_broadcast": (7, False, "The broadcast", "Day {day}, eight in the morning. The emergency broadcast: stay indoors, lock your doors, avoid the injured."),
    "broadcast_head": (8, False, "Aim for the head", "Day {day}. The broadcast changes. The infected do not stop for wounds. Destroy the brain. {heard} people hear it."),
    "broadcast_base": (9, False, "The rescue point", "Day {day}. A new message: the National Guard is holding Camp Greywater. Survivors, make your way there by daylight."),
    "base_silent": (9, False, "Silence", "Day {day}. The message that should have said where to go never comes. Camp Greywater has stopped answering the radio."),
    "base_fell": (10, False, "The base falls", "Camp Greywater falls. The last soldiers are gone, and the radio is still telling people to come."),
    "reached_base": (8, False, "The gate", "{who} makes it across the county to the gate of Camp Greywater. The Guard lets {pron_obj} in."),
    "airlift": (11, False, "One helicopter", "Day {day}, noon. One helicopter, and {people} seats. Children first, then the hurt. {left_behind} people watch it leave."),
    "broadcast_last": (7, False, "Static", "Day {day}. The broadcast is a recording now, the same eleven words on a loop. Help is coming. Nobody believes it."),
    "quarantine_put_down": (9, True, "Quarantine", "The bite was found at the gate. When {who} turns, the Guard is already waiting."),
    "retaken": (8, True, "Taken back", "{building}: the dead are out, the door is boarded again. Someone lives here now."),
    # Named characters' choices (the engine logs why): the moments that make a viewer pick someone to root for.
    "decision_flee": (7, False, "Run", "{who} runs. There are more of them than {pron_low} thought."),
    "decision_fight": (8, False, "Stand", "One of them is {near} away. {who} turns and faces it."),
    "decision_help": (8, True, "Help", "{who} kneels by a man who looks sick and bleeding. Nobody has told {pron_obj} what this is yet."),
    "decision_barricade": (6, True, "The door", "{who} drags a cabinet against the door. It won't hold forever."),
    "decision_gather": (7, False, "Family", "{who_s} family is somewhere out there. {pron} goes to find them."),
    "decision_scavenge": (6, False, "Supply run", "Nothing left to eat. {who} goes out for food."),
    "decision_evacuate": (7, False, "East", "{who} heads for the river. Someone said the dead can't cross water."),
    "decision_hide": (6, True, "Hide", "{who} hides, and doesn't make a sound."),
    "decision_frozen": (7, False, "Frozen", "{who} can't move."),
    "decision_shelter": (5, True, "Inside", "{who} gets inside and locks the door behind {pron_obj}."),
    "decision_block_bridge": (7, False, "The bridge", "{who} has orders to hold the bridge."),
    "saw_the_dead": (7, False, "First sight", "{who} sees one of them for the first time, {dist} metres away."),
    "joined_group": (5, False, "Together", "{who} falls in with a group. Safer in numbers. Maybe."),
    "bite_discovered": (10, True, "Found out", "They find the bite on {who}. {decision_s}"),
    "dog_fought": (6, False, "The dog", "A dog throws itself at one of them, and buys its family a few seconds."),
    "helicopter": (6, False, "Camp Greywater", "A Guard helicopter lifts off from Camp Greywater. Its rotors are the loudest thing in the county."),
    "bridge_blocked": (7, False, "The bridge", "The bridge is blocked. Nothing crosses the river now without someone deciding it can."),
    "breach": (9, True, "Breach", "The door of {building} gives way. {inside} people are inside."),
    "bitten": (9, False, "Bitten", "{who} is bitten on the {site}. {pron} has about {hours} hours left."),
    "amputation": (10, True, "The only cure", "{who} loses the {site} to a nurse with a steady hand. It's the only thing that works."),
    "turned": (8, True, "Turned", "{who} turns at {time}. {n} people are in the room."),
    "killed_zombie": (4, False, "Fighting back", "{who} puts one down. {ammo}"),
    "learned_river": (8, False, "The river", "{who} swims for it. The dead follow to the water's edge, and stop. They can't swim."),
    "dog_barked": (6, False, "The dog", "{who_s} dog smells it first. The barking wakes the family, and everything else within earshot."),
    "dog_died": (6, False, "Good dog", "{who_s} dog doesn't come back."),
    "food_ran_out": (5, True, "Empty shelves", "The food runs out in {building}. {inside} people, no plan."),
    "barricaded": (5, True, "Boards", "They board up {building}. It will hold, for a while."),
    "learned_bites": (9, True, "The rule", "{who} watches a bitten man die and get up again. Now someone in Greywater knows the rule: the bite is what spreads it."),
    "window_broken": (8, False, "Glass", "One of them can't break plate glass. It takes {bodies}, leaning on it together. Then it goes."),
    "first_car_leaves": (7, False, "Leaving", "The first family loads the car and goes. Nobody tells the neighbours."),
    "traffic_jam": (8, False, "Gridlock", "{cars} cars, all trying to leave by the same road. The horns are the loudest thing in town, and the dead come to see."),
    "car_overrun": (10, False, "Stopped", "The car stops. {dead} of them close in around it. {inside} people inside."),
    "left_town": (6, False, "Out", "{inside} people make it out on {road}. Whatever is waiting there, it isn't here."),
    "car_alarm": (6, False, "Car alarm", "One of them bumps a parked car. The alarm goes off, and every corpse for blocks turns toward it."),
    "panic_buying": (7, True, "The queue", "The rumour reaches the shops before the dead do. {who} queues at {building} with half the street: water, cans, batteries."),
    "shelves_empty": (5, True, "Nothing left", "{building} is empty. Whatever happens next, nobody is buying their way out of it."),
    "power_out": (9, False, "The grid", "Day {day}, {time}. The power goes out across Greywater. From now on, the only lights in town are generators. And the dead can hear every one of them."),
    "food_spoiled": (5, True, "The fridge", "Four hours without power. Everything in the fridges is going off."),
    "generator_died": (7, False, "Fuel", "The generator at {building} coughs and stops. The fuel is gone, and so is the light."),
    "taps_dry": (9, True, "The taps", "Day {day}. The water tower is empty and the pumps have no power. The taps run dry."),
    "rationing": (5, True, "Half rations", "{inside} people in {building}, and not enough {what} for all of them. Half rations, starting now."),
    "fetched_water": (8, False, "The river", "{who} walks to the river with two empty jugs. The water is the easy part. The walk back is the problem."),
    "got_sick": (6, True, "Bad water", "{who} drank the river water without boiling it. A day later, standing up is hard."),
    "died_of_thirst": (9, True, "Thirst", "{who} was never bitten. The water ran out. In Greywater, even that isn't the end."),
    "died_of_illness": (7, True, "Fever", "{who} wasn't killed by the dead. It was the water."),
    "crashed": (8, False, "Crash", "In the panic, a car hits another. {inside} people climb out onto a street that isn't empty."),
    "turned_in_car": (9, False, "The back seat", "Somebody in the back seat was bitten and said nothing. On the road out, they turn."),
    "hit_pedestrian": (8, False, "Panic", "A driver who has stopped caring doesn't brake."),
    "horde_arrives": (8, False, "From outside", "{size} of the dead walk in from {district}. Nobody saw them coming."),
    "refugees_arrive": (5, False, "Refugees", "{inside} people walk in from {district}. They've already lost everything once."),
}
ROADS = {"west_hwy": "the westbound highway", "east_hwy": "the eastbound highway", "north_w": "the north road",
         "north_e": "the north county road", "east_main": "Main Street east", "east_82": "Route 82"}


# The engine's cast can hand a name to someone of the other sex (a role with nobody of the intended sex): the viewer
# sees a woman tagged "Owen". Shown names follow the person (director, HUD and the render all use fix_name).
SWAP = {0: {"Cole": "Nicole", "Owen": "Olivia", "Marcus": "Marsha", "Eli": "Ella", "Vince": "Vivian", "Hank": "Hannah",
            "Dale": "Dahlia", "Luke": "Lucy", "Carl": "Carol"},
        1: {"Dana": "Dan", "Ruth": "Rufus", "Tessa": "Tom", "Maya": "Mason", "Carol": "Carl", "Nadia": "Nathan", "Nicole": "Cole"}}


def first_name(name):
    """What the narrator calls someone: "Sgt. Maya Ortiz" -> "Maya", not "Sgt."."""
    parts = name.split()
    return parts[1] if len(parts) > 1 and parts[0].endswith(".") else (parts[0] if parts else name)


def fix_name(name, sex):
    parts = name.split()
    k = 1 if parts and parts[0].endswith(".") and len(parts) > 1 else 0      # "Sgt. Maya Ortiz": the first name is second
    if parts:
        parts[k] = SWAP.get(int(sex), {}).get(parts[k], parts[k])
    return " ".join(parts)


def outbreak_stage(alive, infected, walking, alive_day_ago, pop):
    """The outbreak's stage for the HUD and chapter titles, from the town's numbers (pop: alive at the start)."""
    if alive == 0:
        return "WIPED OUT"
    if alive > 0.6 * pop:
        return "SPREADING"
    if infected + walking < alive / 10:
        return "CONTAINED"
    if alive > 0.1 * pop:
        return "CRITICAL"
    return "HOLDING OUT" if alive_day_ago - alive <= max(1, 0.05 * alive_day_ago) else "COLLAPSED"


def place_of(plan, x, y):
    for b in plan["buildings"]:
        if b["kind"] != "compound" and b["x"] <= x < b["x"] + b["w"] and b["y"] <= y < b["y"] + b["h"]:
            return b
    return None


def clock(t):
    s = int(t * 2)
    return f"{s // 3600 % 24:02d}:{s // 60 % 60:02d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--minutes", type=float, default=9, help="target episode length (8+ unlocks mid-roll ads)")
    ap.add_argument("--days", type=int, default=0, help="tell only days 1..N of the run (0: all of it)")
    ap.add_argument("--name", default="episode", help="episode folder inside the run (a pilot and the real cut can coexist)")
    a = ap.parse_args()
    plan = json.load(open(os.path.join(a.run, "plan.json")))
    people = json.load(open(os.path.join(a.run, "people.json")))
    cast_path = os.path.join(a.run, "cast.json")
    cast = json.load(open(cast_path)) if os.path.exists(cast_path) else {}
    cast_ids = {int(k) for k in cast}
    sex = [p["sex"] for p in json.load(open(os.path.join(a.run, "people_all.json")))]
    named = {int(k): fix_name(v["name"], sex[int(k)]) for k, v in people.items()}
    roles = {int(k): (r[0].lower() + r[1:]) if r[1:2].islower() else r for k, r in ((k, v.get("role", "")) for k, v in people.items())}
    stories = {int(k): v["story"] for k, v in people.items() if v.get("story")}
    named.update({int(k): fix_name(v["name"], sex[int(k)]) for k, v in cast.items()})
    stats = [l.strip().split(",") for l in open(os.path.join(a.run, "stats.csv")) if l.endswith("\n")][1:]   # a running sim may be mid-line
    pop = int(stats[0][3]) + int(stats[0][4]) if stats else 0
    events = [json.loads(l) for l in open(os.path.join(a.run, "events.jsonl")) if l.endswith("\n")]
    events = [{**e, "kind": f"decision_{e['action']}"} if e["kind"] == "decision" else e for e in events]   # one beat per kind of choice
    if a.days:                                                       # a 10-day episode of a run that goes on to 100
        events = [e for e in events if e["day"] <= a.days]
        stats = [r for r in stats if int(r[1]) <= a.days]
    t_end = events[-1]["tick"] if events else 0
    days = t_end // TPD + 1
    # The protagonist: the named character with the most story moments who lives past day 1 (the viewer needs
    # one person to follow). The cast, if there is one, wins.
    turned_day1 = {e.get("id") for e in events if e["kind"] == "turned" and e["day"] == 1}
    moments = collections.Counter(e["id"] for e in events if e.get("id") in named and e["kind"] in BEATS and e["id"] not in turned_day1)
    hero = next(iter(cast_ids), None) if cast_ids else (moments.most_common(1)[0][0] if moments else None)

    # Candidate beats: interesting kinds, cast members preferred, first of each kind always.
    seen = collections.Counter()
    cands = []
    for e in events:
        k = e["kind"]
        if k not in BEATS or "x" not in e:
            continue
        pri, interior, cap, nar = BEATS[k]
        who = e.get("id")
        if who is not None and (who in cast_ids or who == hero):
            pri += (4 + 2 * (who == hero)) if pri >= 7 else 2           # their small choices don't outrank the big moments
        elif who is not None and k in ("bitten", "turned", "killed_zombie", "amputation", "dog_barked", "dog_died") and who not in named:
            continue
        if k == "breach" and e.get("people_inside", 0) < 3:
            continue
        if k == "turned" and e.get("people_with_them", 0) < 3 and who not in cast_ids:
            continue
        if k in ONCE and seen[("first", k)]:
            continue
        act_k = (act_of(e["day"], days), k)                    # two of a kind per act, so late acts have moments too
        if seen[act_k] >= 3 and who not in cast_ids:
            continue
        seen[act_k] += 1
        if seen[act_k] == 1 and seen[("first", k)] == 0:
            pri += 3
        seen[("first", k)] += 1
        cands.append((pri, e))
    def fmt(e, tpl):
        i = e.get("id")
        name = named.get(i) or ("A woman" if i is not None and sex[i] == 0 else "A man" if i is not None else "Someone")
        first = first_name(name) if i in named else name
        b = place_of(plan, e["x"], e["y"])
        place = (b.get("name") or b["kind"]) if b else "the street"
        hours = e.get("turns_in_h")
        return tpl.format(who=first, who_s=first + "'s", name=name, pron="She" if i is not None and sex[i] == 0 else "He",
                          pron_obj="her" if i is not None and sex[i] == 0 else "him", heard=(f"{e['heard']:,}" if isinstance(e.get("heard"), int) else e.get("heard", "Thousands of")),
                          pron_low="she" if i is not None and sex[i] == 0 else "he", dist=round(e.get("distance_m", 30)),
                          near=(lambda m: f"{m[1]} metres" if m else "a few metres")(re.search(r"nearest (\d+) m", e.get("why", ""))),
                          decision_s=(e.get("decision", "").split(";")[0].strip().capitalize() + ".") if e.get("decision") else "",
                          people=e.get("people", "a few"), left_behind=e.get("left_behind", "The rest of the"),
                          place=place, time=clock(e["tick"]), day=e["day"], n=e.get("witnesses", e.get("people_with_them", "Several")),
                          building=e.get("building", place), inside=e.get("people_inside", e.get("people", "Several")),
                          site=e.get("site", "arm"), hours=max(1, round(hours)) if hours else "a few", bodies=e.get("bodies", "a crowd"),
                          cars=e.get("cars", "Dozens of"), dead=e.get("dead_around", "a crowd"), road=ROADS.get(e.get("road"), "the road out"),
                          district=e.get("district", "the next town"), size=e.get("size", "Dozens"), what=e.get("what", "food"),
                          ammo=f"{e['ammo_left']} rounds left." if "ammo_left" in e else "No gun. Just whatever was in reach.")

    # Keep the best beats that fit the target length, in story order. No two beats tell the same moment
    # (within a minute and 40 m), nobody has the same kind of moment twice, and each narration template is heard once
    # (the protagonist's own moments excepted).
    # The story in acts (disbelief, collapse, holding out, the long quiet): each act gets its share of the
    # running time, so a 100-day episode doesn't spend nine minutes on day 1. Unused time rolls to the next act.
    budget_all, chosen, used, tpl_uses = a.minutes * 60 - 8 - SETUP_S - OUTRO_S - MAP_S * min(days, 12), [], set(), collections.Counter()
    acts = sorted({act_of(e["day"], days) for _, e in cands})
    share = {k: ACT_SHARE[k] for k in acts}
    carry = 0.0
    for k in acts:
        budget = budget_all * share[k] / sum(share.values()) + carry
        for pri, e in sorted((c for c in cands if act_of(c[1]["day"], days) == k), key=lambda c: -c[0]):
            tpl = BEATS[e["kind"]][3]
            line = fmt(e, tpl)
            twice = "{who" in tpl and e.get("id") in named                 # a named template may be heard for two people
            near_twin = any(BEATS[c["kind"]][3] == tpl and abs(c["tick"] - e["tick"]) < 6 * 60 * TPM for _, c in chosen)
            small = BEATS[e["kind"]][0] < 7 and e.get("id") is not None
            if small and sum(1 for _, c in chosen if c.get("id") == e.get("id") and BEATS[c["kind"]][0] < 7) >= 2:
                continue                                                   # two small moments per person is plenty
            again = e.get("id") is not None and any(c.get("id") == e.get("id") and c["kind"] == e["kind"] for _, c in chosen)
            if line in used or again or near_twin or (tpl_uses[tpl] >= (2 if twice else 1) and e.get("id") != hero) or any(abs(e["tick"] - c["tick"]) < TPM and math.hypot(e["x"] - c["x"], e["y"] - c["y"]) < 40 for _, c in chosen):
                continue
            cost = shot_seconds(pri, fmt(e, BEATS[e["kind"]][3])) + (1.5 if all(c["day"] != e["day"] for _, c in chosen) else 0)
            if budget - cost < 0:
                continue
            budget -= cost
            used.add(line); tpl_uses[tpl] += 1
            chosen.append((pri, e))
        carry = budget
    chosen.sort(key=lambda c: c[1]["tick"])

    shots = []
    # Cold open: a flash-forward to the most dramatic moment after day 1, then the story starts at the beginning.
    later = [c for c in chosen if c[1]["day"] > 1] or chosen
    # The hook (scored with yt-script's hookscore: 74 and 69). The stronger one makes a claim, so it is only
    # used when this run bears it out: by the start of day 3 fewer than a quarter are still alive.
    day3 = next((r for r in stats if int(r[1]) == 3), None)
    if day3 and int(day3[3]) + int(day3[4]) < 0.25 * pop:
        hook = "You have 48 hours before anyone in this town fights back. That is why almost nobody makes it to day 3."
    else:
        hook = f"You think a town of {pop:,} can stop four bitten people. Watch why it cannot, until day {days}."
    if later:
        top = max(later, key=lambda c: (BEATS[c[1]["kind"]][0], c[0]))      # the biggest event, not the hero's smallest
        shots.append({"type": "beat", "cold_open": True, **beat_shot(plan, top[1], named, cast_ids | {hero}, fmt, top[0]), "narration": hook})
    span = f"{days} day{'s' if days != 1 else ''}"
    # The turn (0:15-0:45): say what this is, over the whole town at midnight, then the story starts.
    shots.append({"type": "wide", "day": 1, "time": "00:00", "tick": 0, "seconds": SETUP_S, "speed": 30.0, "center": [320, 230],
                  "size": 190, "cut": [], "follow": "", "focus": "", "place": "GREYWATER", "caption": "Greywater, midnight",
                  "kind": "setup", "day_title": "GREYWATER", "day_sub": f"{pop:,} PEOPLE  \u00b7  4 HIDDEN BITES",
                  "narration": f"I built a town of {pop:,} people. Four of them were bitten last night, and told no one. Then I "
                  "pressed play. From here on, every choice is theirs. I just watch."})
    day_shown, last_stage = 1, "SPREADING"                         # the title card covers day 1
    import bisect
    ticks_ = [int(r[0]) for r in stats]
    row_at = lambda t: stats[max(0, bisect.bisect_right(ticks_, t) - 1)] if stats else None
    met, ruled = set(), set()
    for pri, e in chosen:
        shot = {"type": "beat", **beat_shot(plan, e, named, cast_ids | {hero}, fmt, pri)}
        k, who = e["kind"], e.get("id")
        if k == "turned" and e.get("hid_bite") and who in named:           # a callback to a bite we were told about
            shot["narration"] = (fmt(e, "Remember {who}? {pron} never told anyone about the bite. At {time}, {pron_low} turns.") if who in met
                                 else fmt(e, "{pron} never told anyone about the bite. At {time}, {pron_low} turns."))
        pre = ""
        if who in named and who not in met and k != "first_turn":          # meet each character once, by name and role
            met.add(who)
            role = roles.get(who, "")
            story = stories.get(who, "")
            if story:                                                      # the bitten we were told about: their own story
                pre = f"{named[who]}. " + ". ".join(story.split(". ")[:2]).rstrip(".") + ". "
            elif named[who] in PLANTS:                                     # the plant says what matters; keep the role short
                pre = f"{named[who]}, {', '.join(role.split(', ')[:2])}. {PLANTS[named[who]][0]} "
            else:
                pre = f"{named[who]}{', ' + role if role else ''}. " + ("Remember that name. " if who == hero else "")
        elif who in named and named[who] in PLANTS:                        # the payoff
            calls = PLANTS[named[who]][1]
            pre = calls.get(k, calls.get("*", ""))
        for key, (head, text, line) in RULES.items():                     # explain a rule the first time it bites
            if k in key and head + text not in ruled:
                ruled.add(head + text)
                shot["panel_head"], shot["panel_text"] = head, text
                shot["narration"] = ((line + " " + shot["narration"]) if line.startswith(("Here", "Every", "A bite"))
                                     else (shot["narration"] + " " + line)).strip()
                break
        shot["narration"] = singular(pre + shot["narration"])
        if e["day"] != day_shown:                                          # a new day opens on the whole town, from above
            day_shown = e["day"]
            t_map = max((day_shown - 1) * TPD, e["tick"] - 1800)       # inside the day it names
            row, ago = row_at(t_map), row_at(max(0, t_map - TPD))           # the HUD's own moment
            mp = {"type": "map", "day": day_shown, "time": "", "tick": t_map, "seconds": MAP_S, "speed": 60.0,
                  "center": [500, 270], "size": 1000, "cut": [], "follow": "", "focus": "", "place": "", "caption": "",
                  "kind": "map", "day_title": f"DAY {day_shown}", "day_sub": "", "narration": f"Day {day_shown}."}
            if row:
                alive = int(row[3])                                       # the HUD's ALIVE: not yet bitten
                mp["day_sub"] = f"{alive:,} ALIVE"
                mp["narration"] = f"Day {day_shown}. {alive:,} people are still alive."
                stage = outbreak_stage(alive, int(row[4]), int(row[5]), int(ago[3]) if ago else alive, pop)
                if stage != last_stage:                                    # say the stage when it changes
                    mp["day_sub"] += f"  \u00b7  {stage}"
                    mp["stage"] = last_stage = stage
                    mp["narration"] += " " + STAGE_LINE.get(stage, "")
            shots.append(mp)
        shots.append(shot)
    # The payoff: answer "who survives?" out loud, then one ask.
    last = stats[-1] if stats else None
    if last:
        alive_end = int(last[3])                                  # as the HUD counts them: not bitten
        st_end = outbreak_stage(int(last[3]), int(last[4]), int(last[5]) if len(last) > 5 else 0,
                                int(row_at(int(last[0]) - TPD)[3]), pop)

        fate = ""
        if hero is not None:
            hname = first_name(named[hero])
            out_p = os.path.join(a.run, "outcomes.json")
            st_h = json.load(open(out_p))["state"][hero] if os.path.exists(out_p) else None
            turned_h = next((e for e in reversed(events) if e["kind"] == "turned" and e.get("id") == hero), None)
            fate = (f" {hname} turned on day {turned_h['day']}." if turned_h else "" if st_h is None   # unknown: claim nothing
                    else f" {hname} is still alive." if st_h == 0 else f" {hname} was bitten, and is running out of time." if st_h == 1
                    else f" {hname} did not make it.")
        county = f" Across the county, {int(last[11]) + alive_end:,} of 40,000." if len(last) > 11 else ""
        shots.append({"type": "map", "day": int(last[1]), "time": clock(int(last[0])), "tick": max(0, int(last[0]) - 900),
                      "seconds": OUTRO_S, "speed": 30.0, "center": [500, 270], "size": 1000, "cut": [], "follow": "", "focus": "",
                      "place": "", "caption": "", "kind": "outro", "stage": st_end, "title_hold": True,
                      "day_title": f"AFTER {span.upper()}", "day_sub": f"{alive_end:,} OF {pop:,} ALIVE  \u00b7  {st_end}",
                      "narration": f"{pop:,} people woke up in Greywater on day one. After {span}, {alive_end:,} are still alive.{fate}"
                                   f"{county} I never stepped in once. Which building would you have run to? Tell me in the comments."})
    # Close shots at night in a place nobody lights (homes, shops, the street; everywhere once the grid is down) get
    # more moonlight, or they render black. Lit places (the hospital, flats, the base) keep their own light.
    power_t = next((e["tick"] for e in events if e["kind"] == "power_out"), None)
    for s in shots:
        hour = (s["tick"] % TPD) / (TPD / 24)
        b = place_of(plan, *s["center"])
        if s["type"] == "beat" and s["size"] <= 30 and (hour < 6.5 or hour >= 17.5) and (
                (power_t is not None and s["tick"] >= power_t) or b is None or b["kind"] not in LIT_KINDS):
            s["night_fill"] = True
    out = os.path.join(a.run, a.name)
    os.makedirs(out, exist_ok=True)
    meta = {"days": days, "pop": pop, "alive_end": int(stats[-1][3]) if stats else pop}
    json.dump({"cast": cast, "hero": named.get(hero, ""), "meta": meta, "shots": shots}, open(os.path.join(out, "shots.json"), "w"), indent=1)
    total = sum(shot_seconds(s.get("pri", 0), s.get("narration", "")) for s in shots)
    print(f"{len(shots)} shots, ~{total / 60:.1f} min")
    for s in shots:
        print(s["type"], s.get("day", ""), s.get("time", ""), s.get("caption", s.get("title", "")))


SETUP_S, OUTRO_S, MAP_S = 12.0, 16.0, 6.0
ONCE = {"refused_entry"}                                   # moments that only work the first time
LIT_KINDS = {"hospital", "motel", "apartment", "police", "hq", "barracks", "armory"}   # lit all night while the grid is up
MAP_KINDS = {"broadcast_head", "broadcast_base", "base_silent", "refugees_arrive", "left_town"}   # logged where there is nothing to see
# Facts planted when a character is introduced, paid off when they matter (both true to the run: engine.py sets
# Vince's 6,000 rounds and Hank's bunker). name -> (plant, {event kind or "*": callback prefix}).
PLANTS = {
    "Vince Madsen": ("He keeps 6,000 rounds in the back of his shop. Remember that.", {"killed_zombie": "Remember the 6,000 rounds? ", "decision_fight": "Remember the 6,000 rounds? "}),
    "Hank Pruitt": ("He has a steel bunker in his backyard, and it opens for his family only. Remember that.",
                    {"*": "Remember Hank's bunker? "}),
}
# The first time a rule matters, the HUD names it and the narrator explains it once (true to RULES.md).
RULES = {
    ("first_witnessed_bite",): ("RULE", "NOBODY BELIEVES IT FOR 48 HOURS",
                                "Here is the first rule. For 48 hours, nobody here understands what the dead are. They see a sick man, not a corpse."),
    ("sirens", "alarm", "church_bell", "car_alarm", "dog_barked"): ("RULE", "THE DEAD FOLLOW SOUND", "Remember this rule: the dead follow sound."),
    ("decision_frozen", "decision_flee", "decision_hide"): ("NERVE", "HOW CLEARLY YOU THINK WHEN SCARED",
                                                           "Everyone here carries a number called nerve: how clearly they think while they are scared."),
    ("bitten",): ("RULE", "A BITE: MINUTES TO A DAY",
                  "A bite on the neck turns you in minutes. On the hand, it can take more than a day."),
    ("breach",): ("BE HONEST", "HOLD THE DOOR, OR RUN?",
                  "So, be honest. When the door starts to give, do you hold it, or run for the back? Tell me in the comments."),
    ("broadcast_base", "base_silent"): ("YOUR CALL", "STAY HOME, OR CROSS TOWN TO THE BASE?",
                                       "Your call: stay behind your own door, or walk a kilometre through a dead town to reach the base?"),
    ("broadcast_head",): ("RULE", "DESTROY THE BRAIN", ""),
}
ACT_SHARE = {0: 0.38, 1: 0.30, 2: 0.18, 3: 0.14}                   # disbelief, collapse, holding out, the long quiet


STAGE_LINE = {"CRITICAL": "The outbreak is out of control.", "COLLAPSED": "Greywater has collapsed.",
              "HOLDING OUT": "The ones left are holding on.", "CONTAINED": "For now, it's contained.", "WIPED OUT": "Nobody is left."}


def singular(text):
    """'1 people watch it happen' -> '1 person watches it happen' (templates are written for crowds)."""
    import re

    def one(m):
        v = m.group(1)
        return "1 person " + v + ("es" if v.endswith(("ch", "sh", "s", "x")) else "s")
    text = re.sub(r"(?<![\d,])1 people (\w+)", one, text)
    text = re.sub(r"(?<![\d,])1 metres\b", "1 metre", text)
    text = re.sub(r"(^|[.?!] )1 (person|car)\b", r"\1One \2", text)        # no digit at the start of a sentence
    return re.sub(r"(?<=[a-z,] )(A man|A woman|Someone)\b", lambda m: m.group(1).lower(), text)   # 'When A man turns'


def act_of(day, days):
    """Which act a day belongs to: days 1-2, 3-7, 8-30, then the rest (scaled down for short runs)."""
    f = 1.0 if days >= 60 else days / 60
    return 0 if day <= max(1, 2 * f) else 1 if day <= max(2, 7 * f) else 2 if day <= max(3, 30 * f) else 3


def shot_seconds(pri, narration):
    """How long a shot will really run: the narration sets it when it is longer (Kokoro at 1.05: ~2.5 words a second)."""
    return max(beat_seconds(pri), len(narration.split()) / 2.5 + 1.2)


def beat_seconds(pri):
    """Big moments get time; small ones are quick cuts (narration can still make a shot longer)."""
    return 9.0 if pri >= 13 else 7.0 if pri >= 10 else 5.0 if pri >= 8 else 3.5


def beat_shot(plan, e, named, cast_ids, fmt, pri=None):
    base, interior, cap, nar = BEATS[e["kind"]]
    pri = base if pri is None else pri
    b = place_of(plan, e["x"], e["y"])
    inside = interior and b is not None and b["kind"] not in ("hospital", "school", "store") or (b is not None and b["kind"] == "bunker")
    who = e.get("id")
    follow = named.get(who) if (who in cast_ids and not inside) else ""
    cx, cy, size = e["x"], e["y"], 13 if inside else (18 if follow else 24)        # close enough to read who is who
    if e["kind"] == "breach" and b is not None and b.get("doors"):     # the dead are at the door, not in the middle
        d0 = b["doors"][0]
        cx, cy, size = 0.6 * (d0["x"] + 0.5) + 0.4 * e["x"], 0.6 * (d0["y"] + 0.5) + 0.4 * e["y"], 22
    pad = next((f for f in plan.get("features", []) if f["kind"] == "helipad_ground"), None)
    if e["kind"] == "airlift" and pad:                            # the helicopter lifting off, not the room it leaves from
        cx, cy, size, inside, b = pad["x"] + pad["w"] / 2, pad["y"] + pad["h"] / 2, 60, False, None
    speed = 4.0 if e["kind"] in ("church_bell", "helicopter", "sirens", "alarm") else 1.0 if pri >= 12 and e["kind"] != "airlift" else 2.0
    if e["kind"] in MAP_KINDS:
        cx, cy, size, speed, inside, follow, b = 500, 270, 1000, 20.0, False, "", None
    if e["kind"] == "power_out":                                   # the whole town going dark, not one building
        cx, cy, size, speed, inside, follow, b = 300, 190, 150, 4.0, False, "", None
    town_wide = e["kind"] in MAP_KINDS or e["kind"] == "power_out"      # no one person to put a card on
    lead = int(3 * speed / 2)                                    # start ~3 screen-seconds before the moment, so it happens on camera
    shot = {"day": e["day"], "time": e["time"], "tick": max(0, e["tick"] - lead), "seconds": beat_seconds(pri), "speed": speed,
            "center": [cx, cy], "size": size,
            "cut": [b["id"]] if (inside and b) else [], "follow": follow,
            "focus": named.get(who, "") if who in cast_ids and not town_wide else "",
            "place": (b.get("name") or b["kind"]).upper() if b else {"airlift": "CAMP GREYWATER", "power_out": "GREYWATER"}.get(e["kind"], ""),
            "caption": cap, "narration": fmt(e, nar), "kind": e["kind"], "pri": pri, "base": base}
    if e["kind"] in MAP_KINDS:
        shot["type"] = "map"
        if e["kind"].startswith("broadcast") or e["kind"] == "base_silent":
            shot["pulse"] = [e["x"], e["y"], "RADIO BROADCAST"]
    elif e["kind"] == "power_out":
        shot["type"] = "wide"
    return shot


if __name__ == "__main__":
    main()
