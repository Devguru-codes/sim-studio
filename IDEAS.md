# New "I simulated X" concepts

Research date: 2026-12-08. View counts come from YouTube search results on that date. Reddit (r/simulation, r/NewTubers) couldn't be read from here, so the evidence is YouTube only.

## What the genre looks like right now

- **The two reference channels are brand new and the format is hot.** Sim Terminal's *I Simulated 100 Days of a Zombie Apocalypse* has 2.1M views after 9 days, and its next video, *I Simulated a Planet for 4 Billion Years*, has 762K after 11 days. Pressed Run's *I Simulated 100 Days on a Cruise Ship With One Infected Passenger* has 277K after 4 days, and *…Inside a Mall With 2,000 People Locked In* has 42K after 1 day.
- **Copycats with a weak hook get almost nothing.** Several "I simulated a town losing power for 100 days" videos from the past week have 2–495 views, and "I simulated the Black Death" videos have 7–104. The same title formula doesn't carry a video. It needs a strong premise and visible quality.
- **Neighbouring formats are big:** Dr. Plants' *Simulating X for 100 Days* (80–125M each, nature, not agents); *I Gave 100 People an Empty Island for 1,000 Years* (The Long Run, 357K in 1 month, plus many "100 X vs 100 Y" clones at 14K–61K within days); *I Simulated Yellowstone Erupting, Day by Day* (Mapocalypse, 551K in 1 month); *I Simulated a Realistic Alien Invasion, Day 1 to Day 98* (Earth 404, 240K in 1 month).
- **The winning pattern:** one contained place, one problem, day-by-day stakes, named people with decisions, and a number on screen. This codebase already does all of that. What changes per concept is the threat, the map and the narration.

## How to read the ratings

- **Easy:** a `--scenario` JSON plus rewritten `BEATS`/title text. No new mechanics.
- **Medium:** new events and a few new behaviours or building kinds in existing files, plus some new render props.
- **Hard:** a new map type, a new kind of threat model, or a new time scale. Expect weeks of work.

The `ZOMBIE` state and its movement (`engine.py`) are really just "a hostile agent that hunts by sight and sound". Several concepts below reuse that slot under a different name and look.

---

### 1. Zombie variants: fast zombies, smart zombies, "the cure fails" (Easy)
**Evidence:** Sim Terminal's zombie video at 2.1M in 9 days is the top result for "I simulated 100 days". A sequel on a proven premise is the safest bet.
- **SCENARIO:** `zombie_speed` (chase 3.0+ for sprinters), `zombie_sight`, `turn_hours` (instant turns), `rot_days`/`rot_floor` (never rot), `door_hp`, `bite_after_ticks`, `broadcast`, `soldiers`, `county_total`.
- **Town/agents/render:** no change.
- **Director:** new title card and a few BEATS lines ("they run now").

### 2. Grid-down: 100 days without power (Easy–Medium)
**Evidence:** weak so far. Five or more videos in the last week, all under 500 views. WorstPlausible's *UK Blackout 10,000 times* has 51K. This only works with a twist (winter, a heatwave, a hospital on generators).
- **SCENARIO:** no zombies at all (patient zero never turns, or `county_total` only), `food` per building, `fatigue_hours`, `trust_*`.
- **Agents:** the `scavenge`, `gather`, `barricade`, `help` actions and the trust and food systems already exist. Looting and raiders reuse `fight`, and a raider gang can reuse the hostile-agent slot. You'd need a new cold/heat health drain in `engine.py`.
- **Director:** new BEATS: `food_ran_out` already exists; add `generator_fails`, `looting`, `first_death_cold`.
- **Render:** turn off lit windows at night (`render3.py`/`assets.py` lighting), add fires in barrels.

### 3. Airborne pandemic in one town (Medium)
**Evidence:** 3Blue1Brown *Simulating an epidemic* (5.2M) and Primer's epidemic simulations (6.2M) prove the topic. Pressed Run's infected cruise ship (277K in 4 days) is the same idea in a box.
- **SCENARIO:** reuse `turn_hours` as incubation and `amputation_*` → treatment, `medic_busy_min`.
- **Agents:** replace bite-only transmission with proximity/indoor transmission in `engine.py` (the `cKDTree` neighbour query is already there). `INFECTED` becomes "sick", and `ZOMBIE` is skipped (sick → recovered or dead). Add quarantine and mask behaviour as `ACTIONS`. The hospital already exists.
- **Director:** new BEATS (`first_case`, `hospital_full`, `school_closed`, `quarantine`).
- **Render:** HUD labels (`STATE` in `compose.py`), masks in `people.py`, ambulances (police/sirens already exist).

### 4. Flood / dam break on the river (Medium)
**Evidence:** "save the city from the flood" game videos get 0.4–7M (Techno Gamerz 6.9M, BeamNG flood 7.1M). Sim-style "tsunami hits a town of 30,000" uploads have tiny views so far, which leaves the space open if the quality is high.
- **Town:** the river is already on the map (`town.py` `RIVER`), and water already slows people (`nav_fields` water cost). You'd add a rising-water field over time (raise the cost and block cells as the water level rises).
- **Agents:** `evacuate` (cars and `traffic.py` jams), `shelter` upstairs (buildings have `floors`), `help`. A new death cause: drowning.
- **Director:** `water_rising`, `bridge_closed` (`bridge_blocked` exists), `rooftop_rescue`, the `helicopter` beat exists.
- **Render:** an animated water plane in `render3.py`, floating cars in `anim.py`.

### 5. Volcano / ashfall day by day (Medium)
**Evidence:** Mapocalypse's *I Simulated Yellowstone Erupting, Day by Day* has 551K in 1 month. *A Day in Pompeii* (33M) shows the long tail.
- **SCENARIO/agents:** ash in the air works as a sight limiter (`human_sight` by day), and roofs collapse from ash weight (reuse door/`glass_hp` damage on buildings). Evacuation and traffic exist. Add breathing damage as a health drain.
- **Director/render:** a grey sky and ash particles in Blender, collapsing roofs in `anim.py`, new BEATS.

### 6. Nuclear strike / fallout shelter on a small town (Medium)
**Evidence:** Kurzgesagt *What if we nuke a city?* (29M) and Neil Halloran's *Simulation of a Nuclear Blast* (20.8M). Those are older and not agent-based, and nobody has done the "100 days in the fallout" agent version yet.
- **SCENARIO:** `broadcast` timing, `food` (bunker/compound already stocked).
- **Agents:** the preppers and bunker (`prepper_went_below`, `refused_entry`) already exist. Add a radiation dose per hour outdoors, with `earth_db`-style shielding by building type, and radiation sickness that reuses `INFECTED` → `DEAD`.
- **Town:** none, or a blast-damage pass (damaged buildings flagged in `plan.json`).
- **Render:** burnt/damaged building variants (`buildings.py`), a flash and shockwave shot.

### 7. Locked inside a mall with 2,000 people (Medium–Hard)
**Evidence:** Pressed Run's mall video has 42K in 1 day. This premise is already taken, so you'd need a different twist (a stadium, a hospital, an airport during a lockdown).
- **Town:** new single-building map generator in `town.py`: shops, food court, service corridors, exits. The navigation grid works at any layout.
- **Agents:** the zombie or infection logic as-is. Food per store (`food` knob), `barricade` on store shutters.
- **Render:** interior assets (`assets.py`/`buildings.py`): shopfronts, escalators, atrium. This is most of the work.

### 8. Cruise ship / plane / train with one infected passenger (Hard)
**Evidence:** Pressed Run's cruise ship has 277K in 4 days.
- **Town:** a new deck-based map (several stacked grids or one flattened layout) in `town.py`. No cars, so `traffic.py` is off. No county, so set `county_total` to the town size.
- **Agents:** cabins replace houses. Crew roles go in `population.py`.
- **Render:** a ship hull, decks and cabins, which means a new asset set. This is the biggest piece.

### 9. Crowd crush at a festival or stadium (Medium–Hard)
**Evidence:** braintruffle's *How Crowds Cross the Point of No Return* (1.3M), Brew's *The Itaewon Halloween Incident, minute by minute* (894K), Wendover *How to Control a Crowd* (4.4M). It's a serious topic: frame it as an explainer, respectfully.
- **Agents:** bodies already push apart (radius 0.3 m). You'd add a density/pressure model and injury from compression, plus panic spread (fear already exists). Short time scale (one evening, not 100 days): the 2 s tick is fine.
- **Town:** a festival ground or stadium map in `town.py`.
- **Director:** a minute-by-minute style instead of day cards. Edit the day-card loop in `director.py`.

### 10. Alien invasion, day 1 to day 100 (Hard)
**Evidence:** Earth 404 *Realistic Alien Invasion, Day 1 to Day 98* (240K in 1 month), Jacopist *A Hyper Realistic Alien Invasion* (2.2M in 2 months).
- **Agents:** reuse the hostile-agent slot with different senses (sight far, no hearing) plus capture instead of bite. The military compound and soldiers already exist (`soldiers` knob, `MILITARY`).
- **Render:** alien figures (`people.py` is figure-generator code, so a new body plan), ships, and beams in `anim.py`. That's most of the work.

### 11. "I gave 100 people an island for 1,000 years" (Hard: different engine)
**Evidence:** the hottest clone format right now. The Long Run has 357K and 155K. Voxel Ages has 61K in 3 days, Petri Planet 22K in 3 days, Interestick 81K in 9 days.
- **Why hard:** the time scale is years, not 2-second ticks. You'd need births, ageing, generations, farming and politics. The `county.py` population-level model (hourly, linked groups) is the closest piece to build on. The renderer (town, people, farms in `rural.py`) can be reused for snapshots.
- Do this as a separate engine that writes the same `plan.json`/`events.jsonl` format, so `director.py` and the renderer still work.

### 12. Black Death in a medieval village (Medium–Hard)
**Evidence:** weak. Several recent uploads have under 110 views. The topic is fine, so a strong execution could still work.
- **Agents:** same as #3 (pandemic), plus fleas and rats (the pets/livestock system in `population.py` and `animals.py`).
- **Town/render:** a medieval village map and buildings (no cars: `traffic.py` off), period clothes in `people.py`. Mostly asset work.

---

## Suggested order

1. **#1 (zombie sequel)**: days of work, proven demand.
2. **#3 (pandemic)** or **#6 (fallout)**: they reuse the town, the HUD and most behaviours, and they're different enough to be a new video.
3. **#4 (flood)**: the river and evacuation traffic are already the best-built parts of the sim.
4. Hard ones only after a channel is established.

## Sources
- Sim Terminal: https://www.youtube.com/@simterminal/videos
- Pressed Run: https://www.youtube.com/@PressedRun/videos
- YouTube searches on 2026-12-08: "I simulated 100 days", "I simulated a pandemic", "I simulated a nuclear attack on a city", "I simulated a blackout city", "I simulated a volcano eruption town", "I simulated an alien invasion", "I simulated a crowd crush", "I gave 100 people an island for 1000 years", "I simulated a flood town", "I simulated a tsunami hitting a town", "I simulated the black death medieval town"
