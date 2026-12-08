"""Shot director: turns a finished run into a shot list -- cold open, title, day cards, and a camera
on every beat worth seeing (first turn, alarms, bites, breaches, preppers, bridges, deaths, the
cast's decisions), each with a caption and a narration line written from the logged facts.

python director.py --run ../runs/v8 [--minutes 6]  ->  <run>/episode/shots.json
"""
import argparse, collections, json, math, os

TPM, TPD = 30, 30 * 60 * 24          # ticks per minute / day (DT = 2 s)

# kind -> (priority, interior shot?, caption template, narration template)
BEATS = {
    "first_turn": (10, True, "Patient zero", "It starts in {place}. {name}, a vet tech, came into the ER last night with a dog bite. At {time}, {who} stops breathing. Then {who} sits up."),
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
    ap.add_argument("--minutes", type=float, default=6, help="target episode length")
    a = ap.parse_args()
    plan = json.load(open(os.path.join(a.run, "plan.json")))
    people = json.load(open(os.path.join(a.run, "people.json")))
    cast_path = os.path.join(a.run, "cast.json")
    cast = json.load(open(cast_path)) if os.path.exists(cast_path) else {}
    cast_ids = {int(k) for k in cast}
    named = {int(k): v["name"] for k, v in people.items()}
    named.update({int(k): v["name"] for k, v in cast.items()})
    stats = [l.strip().split(",") for l in open(os.path.join(a.run, "stats.csv")) if l.endswith("\n")][1:]   # a running sim may be mid-line
    pop = int(stats[0][3]) + int(stats[0][4]) if stats else 0
    events = [json.loads(l) for l in open(os.path.join(a.run, "events.jsonl")) if l.endswith("\n")]
    sex = [p["sex"] for p in json.load(open(os.path.join(a.run, "people_all.json")))]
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
            pri += 4 + 2 * (who == hero)
        elif who is not None and k in ("bitten", "turned", "killed_zombie", "amputation", "dog_barked", "dog_died") and who not in named:
            continue
        if k == "breach" and e.get("people_inside", 0) < 3:
            continue
        if k == "turned" and e.get("people_with_them", 0) < 3 and who not in cast_ids:
            continue
        if seen[k] >= 2 and who not in cast_ids:
            continue
        seen[k] += 1
        if seen[k] == 1:
            pri += 3
        cands.append((pri, e))
    def fmt(e, tpl):
        i = e.get("id")
        name = named.get(i) or ("A woman" if i is not None and sex[i] == 0 else "A man" if i is not None else "Someone")
        first = name.split()[0] if i in named else name
        b = place_of(plan, e["x"], e["y"])
        place = (b.get("name") or b["kind"]) if b else "the street"
        hours = e.get("turns_in_h")
        return tpl.format(who=first, who_s=first + "'s", name=name, pron="She" if i is not None and sex[i] == 0 else "He",
                          pron_obj="her" if i is not None and sex[i] == 0 else "him", heard=e.get("heard", "Thousands of"),
                          people=e.get("people", "a few"), left_behind=e.get("left_behind", "The rest of the"),
                          place=place, time=clock(e["tick"]), day=e["day"], n=e.get("witnesses", e.get("people_with_them", "Several")),
                          building=e.get("building", place), inside=e.get("people_inside", e.get("people", "Several")),
                          site=e.get("site", "arm"), hours=max(1, round(hours)) if hours else "a few", bodies=e.get("bodies", "a crowd"),
                          cars=e.get("cars", "Dozens of"), dead=e.get("dead_around", "a crowd"), road=ROADS.get(e.get("road"), "the road out"),
                          district=e.get("district", "the next town"), size=e.get("size", "Dozens"), what=e.get("what", "food"),
                          ammo=f"{e['ammo_left']} rounds left." if "ammo_left" in e else "No gun. Just whatever was in reach.")

    # Keep the best beats that fit the target length, in story order. No two beats tell the same moment
    # (within a minute and 40 m), and each narration template is heard once (the protagonist's own moments excepted).
    budget, chosen, used = a.minutes * 60 - 8, [], set()
    for pri, e in sorted(cands, key=lambda c: -c[0]):
        line = BEATS[e["kind"]][3] if e.get("id") != hero else fmt(e, BEATS[e["kind"]][3])
        if line in used or any(abs(e["tick"] - c["tick"]) < TPM and math.hypot(e["x"] - c["x"], e["y"] - c["y"]) < 40 for _, c in chosen):
            continue
        cost = beat_seconds(pri) + (1.5 if all(c["day"] != e["day"] for _, c in chosen) else 0)
        if budget - cost < 0:
            break
        budget -= cost
        used.add(line)
        chosen.append((pri, e))
    chosen.sort(key=lambda c: c[1]["tick"])

    shots = []
    # Cold open: a flash-forward to the most dramatic moment after day 1, then the story starts at the beginning.
    later = [c for c in chosen if c[1]["day"] > 1] or chosen
    if later:
        top = max(later, key=lambda c: c[0])
        shots.append({"type": "beat", "cold_open": True, **beat_shot(plan, top[1], named, cast_ids | {hero}, fmt, top[0])})
    span = f"{days} day{'s' if days != 1 else ''}"
    shots.append({"type": "card", "title": f"I simulated {span} of a zombie outbreak", "sub": f"{pop:,} people. Four of them already bitten.", "seconds": 2.5})
    day_shown, last_stage = 1, "SPREADING"                         # the title card covers day 1
    first_row = {}
    for r in stats:
        first_row.setdefault(int(r[1]), r)
    for pri, e in chosen:
        if e["day"] != day_shown:
            day_shown = e["day"]
            row, ago = first_row.get(day_shown), first_row.get(day_shown - 1)
            card_ = {"type": "card", "title": f"Day {day_shown}", "sub": "", "seconds": 1.5}
            if row:
                alive = int(row[3])
                card_["sub"] = f"{alive + int(row[4]):,} alive"
                stage = outbreak_stage(alive, int(row[4]), int(row[5]), int(ago[3]) if ago else alive, pop)
                if stage != last_stage:                             # say the stage when it changes
                    card_["sub"] += f"  ·  {stage}"
                    card_["stage"] = last_stage = stage
            shots.append(card_)
        shots.append({"type": "beat", **beat_shot(plan, e, named, cast_ids | {hero}, fmt, pri)})
    out = os.path.join(a.run, "episode")
    os.makedirs(out, exist_ok=True)
    json.dump({"cast": cast, "hero": named.get(hero, ""), "shots": shots}, open(os.path.join(out, "shots.json"), "w"), indent=1)
    total = sum(s.get("seconds", 0) for s in shots)
    print(f"{len(shots)} shots, ~{total / 60:.1f} min")
    for s in shots:
        print(s["type"], s.get("day", ""), s.get("time", ""), s.get("caption", s.get("title", "")))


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
    speed = 4.0 if e["kind"] in ("church_bell", "helicopter", "sirens", "alarm") else 1.0 if pri >= 12 else 2.0
    lead = int(3 * speed / 2)                                    # start ~3 screen-seconds before the moment, so it happens on camera
    return {"day": e["day"], "time": e["time"], "tick": max(0, e["tick"] - lead), "seconds": beat_seconds(pri), "speed": speed,
            "center": [e["x"], e["y"]], "size": 13 if inside else (18 if follow else 24),     # close enough to read who is who
            "cut": [b["id"]] if (inside and b) else [], "follow": follow, "focus": named.get(who, "") if who in cast_ids else "",
            "place": (b.get("name") or b["kind"]).upper() if b else "", "caption": cap, "narration": fmt(e, nar), "kind": e["kind"]}


if __name__ == "__main__":
    main()
