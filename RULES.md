# Simulation rules

Every rule the simulation follows, in plain words. The numbers live in `SCENARIO` at the top of
[sim/engine.py](sim/engine.py). Change them there, or override them with `--scenario file.json`.
Why the rules are what they are is in [RESEARCH.md](RESEARCH.md).

## Time and space

- One tick is **2 seconds**, a sim minute is 30 ticks, and a day is 43,200 ticks.
- One map cell is **1 metre**. The town is 1,000 × 540 m, with a river, two bridges, a highway and farms.
- **Walls hold:** movement checks points every 0.9 m along a step (so no 1 m wall fits between two), not just where it lands. A
  lunge covers 3 m and a sprint up to 10 m per tick, so checking only the landing cell let bodies step
  over 1 m walls and locked doors.
- The run is deterministic: **seed 7** gives the same story every time. A checkpoint is saved every
  sim hour, and `replay.py` re-runs any window from one exactly.
- Each tick runs in this order: turning → seeing → hearing → news → fear → decisions → fighting and
  bites → movement → cars → doors → animals → hourly (food, social life, county).

## Who is in the town

- About **5,000 people**: families, couples, singles, students and retirees, with real ages.
  - Most live in houses, the apartment towers and flats over the downtown shops.
  - 60–90 people are in the hospital at midnight (staff and patients).
  - 3 police officers, and 40 National Guard soldiers in the barracks.
  - 3 prepper households have backyard bunkers.
- Each person has personality scores from 1 to 10: nerve, fitness, skill, empathy, leadership,
  honesty and medic skill.
- Some people own guns and ammo, which is more common on farms and among veterans, hunters and preppers.
- Dogs and livestock: a dog barks at the dead, and sometimes fights one off.
- **The county**: 6 more towns and farm districts, about 40,000 people in total. They are modelled
  as whole populations, not individuals. Where the county meets the map, it turns into individuals:
  hordes walk in along the roads and refugees arrive.
- A **reserve** of 1,500 off-map people supplies those arrivals. Once it is used up, nobody else
  arrives: the dead headed for Greywater stay in their district's numbers instead.

## The states

| State | Meaning |
|---|---|
| HUMAN | Alive and not bitten. |
| INFECTED | Bitten. Still a person until they turn. May be hiding it. |
| ZOMBIE | Dead and up. |
| DEAD | Put down for good: the brain is destroyed. The HUD shows this as **PUT DOWN**. |
| ABSENT | Not in Greywater yet (reserve). |

## How it starts

On the night before day 1, a sick stray dog starts a chain of bites: a trucker, a vet tech, her
daughter, and a bartender. That makes **four bitten people**. They are in different parts of town, and
each hides the bite for their own reason. Nobody in Greywater knows anything yet.

**The first 48 hours (days 1 and 2) are disbelief.** People think it's rabies, drugs or a psychotic break. Nobody
can grasp that the dead are dead, so in that time:
- nobody fights to kill, and nobody shoots;
- nobody executes a bitten friend, and no medic amputates;
- people try to help, hold down and restrain the "sick", and get bitten doing it.
- seeing someone die and get up looks like a fit, so nobody learns what a bite means yet;
- anyone who doesn't understand is less afraid (fear from a nearby threat rises at 40% of the rate),
  and a "sick" person inside the building doesn't make them run.

This is why the hospital falls on the first night. After 48 hours, people can learn the truth (see
"What people know"). Change the length with the `disbelief_hours` knob.

## Bites and turning

- **Everyone who dies gets up**, unless the brain is destroyed (Romero rule). This includes people
  who are bitten, mauled, starve, die after an amputation or are hit by a car. Only a shot or a blow
  to the head keeps a body down.
- Time to turn depends on where the bite is:

  | Bite site | Time to turn |
  |---|---|
  | Neck | 6–36 min |
  | Shoulder | 2–8 h |
  | Forearm | 4–20 h |
  | Hand | 6–30 h |
  | Leg | 5–24 h |
  | Mauled by 3 or more | 10–60 min |

- A zombie that grabs someone holds on for **3 ticks (6 s)** before the bite lands. Then it stays busy
  feeding for **40–120 s**, and grabs nobody else in that time. That is what gives a room time to run.
- When 3 or more zombies hold one person, there is a 15% chance per bite that they are **mauled**.
  A mauled body lies where it fell (it no longer acts, and the dead stop treating it as prey) until it
  rises; feeding on it again doesn't restart that clock.
- **Shoves and knock-asides** (breaking free, a car knocking a zombie aside, stepping out of a car) only
  happen if the way is clear of walls.
- **Escape:** each tick, a held person may break free.
  - The chance starts at 30%. Fitness and stamina raise it, and so does each person helping them (+15%).
  - Each extra zombie holding on lowers it by 12%.
  - Escaping leaves an injury.
- **Amputation:** a medic (skill 7 or more) who knows what bites mean, within 4 m, can take off a
  bitten hand, forearm or leg.
  - Success chance: 25% plus 3% per medic skill point.
  - The patient survives about 65% of the time (better with a more skilled medic). If they die, they get up.
  - The medic is busy for 20 minutes per patient.
- **Hidden bites:** the fever shows after about 40% of the time to turn. People sheltering together can
  notice it (15% per hour, scaled by medic skill, and 6× at Guard checkpoints). What happens next
  depends on who is in charge:

  | Who is in charge | What they do |
  |---|---|
  | Nobody there understands bites | Bandage the person and put them to bed. |
  | An empathetic leader | Restrain them in a back room. Restrained zombies work loose (3% an hour, about a day and a half). |
  | A hard, armed leader | Shoot them in the head. They stay down, and the family's trust collapses. |
  | Anyone else | Send them out. |

- Watching someone turn within 12 m teaches everyone nearby **what a bite means**.
- Amputation and shooting a bitten person only happen after the first 48 hours of disbelief.

## The dead

- **Speed:**

  | Mode | Speed |
  |---|---|
  | Wander | 0.3 m/s |
  | Hunt | 0.8 m/s |
  | Chase | 1.15 m/s |
  | Lunge (within 3 m) | 1.6 m/s |

  A walking person moves at 1.3 m/s, and a sprinting one at 2.8–5 m/s while their stamina lasts.
- **They rot:** they get slower each day, down to 35% speed after 50 days.
- **Poor sight:** 10 m by day, 6 m by night. **Good hearing:** see Sound below.
- They go for the loudest recent sound. A louder new sound pulls them off an old goal.
- At night, lit windows pull them from 50 m away.
- **Herding:** idle dead follow a neighbour that is going somewhere, which is how hordes form.
- **Crowds:** bodies push apart from everyone within 0.6 m, including the idle dead. A body pressed
  against a wall still gets pushed aside, and the dead slow to a shuffle (20%) with 5 or more others
  within 0.6 m, so a horde queues at a door instead of packing to dozens a square metre.
- No tools and no doorknobs, so a closed door stops them until they break it. They can't swim.
- They never tire and never sleep.

## Breaking in

- A mob pushes with all its bodies, up to **12** at once. Below the mob size, a door only rattles (10% force).
- **Doors:**

  | Door | Hit points |
  |---|---|
  | House | 90 |
  | Shop (default) | 150 |
  | Hospital, school | 60 |
  | Compound gate | 900 |
  | Armory | 1,500 |
  | Bunker | 2,500 |

  A crowd of 6 or more does 0.04 hp per body per tick. A house door takes about 12 minutes with 6
  bodies and about 6 minutes with 12.
- **Plate glass:** it takes 10 or more bodies, and fewer do nothing. A crowd breaks it in about 5–6 minutes.
  Once it goes, the opening is open to everyone.
- **Car windows:** 6 or more bodies around a stopped car with people inside break in after about 7
  minutes, or about 4 minutes with 12 bodies.
- **Barricading:** people inside pile furniture and boards against the door, adding hit points up to
  6× the door's strength. While 6 or more zombies are pushing, barricading works at only 30% efficiency.
- **Retaking a building:** once every door is shut again, the front door is back to full strength and
  no window is broken, the building no longer counts as broken into (logged as `retaken`).
- People open doors as they pass. People in a panic leave them open.

## The living: how people decide

Every **10 seconds** (staggered), each aware person scores every option. They pick the best,
with a little randomness, because people aren't perfectly rational.

| Action | Who picks it |
|---|---|
| routine | Unaware people go to work (8:00–16:00) or home. Rumour-only people mostly carry on. Nobody works in a bunker, a hen house or on the base except the soldiers. |
| sleep | 23:00–06:30, indoors and with nothing in sight. |
| shelter | Default once warned. Preppers go below at the first rumour and seal the door. |
| barricade | People who understand, indoors, while the door isn't already 3× reinforced. |
| gather | Family is split up: they go home to meet. This comes before fleeing. |
| flee | They see the dead and understand or are scared, or the dead are inside with them. Guns make it less likely. |
| fight | They understand, are armed or skilled, and aren't outnumbered. Soldiers are more likely. |
| help | They see a "sick, bleeding person" before anyone understands. Driven by empathy. |
| hide | Indoors with the dead close and low nerve. |
| scavenge | No food here, hungry, and the capable ones in a group. Night favours the skilled. |
| evacuate | They know the east side is safe, are on the west side, and their family isn't missing. |
| frozen | Fear beats their nerve. This is rare. |
| block_bridge | Police after day 1; from day 2, a third of the soldiers. |

- **Commitment:** once they choose, people stick with it for about 90 s. Only flee or frozen can interrupt.
- **Groups:**
  - Leaders (leadership 7 or more) recruit aware people within 8 m in the same building (or both outside).
  - Followers copy their leader's choice when their own best option is weak, with a chance that grows with their trust.
  - Trust grows by surviving together. People leave a group when trust falls below 2.5.
- **Training:** soldiers, police, veterans and hunters feel only half the fear.
- **Tiredness and morale:** tired, low-morale people lose nerve. After 16 h awake they are exhausted,
  and 6 h of sleep restores them.

## What people know

- **Awareness levels:**

  | Level | Meaning |
  |---|---|
  | 0 | Knows nothing. |
  | 1 | Heard a rumour, a sound, a phone call, or the broadcast. |
  | 2 | Has seen the dead. |

- **Understands** (that the dead are dead and only a ruined brain stops them):
  - impossible during the first 48 hours (disbelief). The day-2 broadcast only teaches "avoid the injured";
  - after that, by watching one for 5 minutes, witnessing a bite up close, or hearing the broadcast
    (50% of listeners);
  - refugees from the county arrive already understanding, once disbelief is over.
  - Only people who understand fight to kill.
- **Knows bites:** learned by watching someone turn, being told, or hearing the broadcast.
- **News spreads:**
  - Every 5 minutes, an aware, awake household phones its members (50% chance each).
  - Awake people within 3 m talk to each other (60%).
  - They share what they know about bites and the safe east side.
- **Emergency broadcasts:** while the grid is up, 75% of people indoors hear each one (TV and radio).
  After the power fails, only battery radios (25%) and rooms on a running generator hear it.

  | When | Says | Teaches |
  |---|---|---|
  | Day 2, 08:00 | "Stay indoors. Lock your doors. Avoid the injured." | Bites; awareness. |
  | Day 3, 12:00 | "Destroy the brain. Anyone bitten will turn." | Everyone who hears it understands. |
  | Day 4, 08:00 | "The Guard is holding Camp Greywater." Only if 8+ soldiers are still alive; otherwise the base is silent. | The base as a rescue point. |
  | Day 14, 08:00 | A recorded loop: "Help is coming." | Nothing. |

- **Quarantine at the base:** a bitten person the Guard holds on the base is put down when they turn,
  as long as any soldier is still alive on the base.
- **The base as a rescue point:** half of the people who heard the day-4 message trust it. They rate Battalion HQ as a shelter
  at `6 − distance/400 m` (1 km away scores 3.5, against 2–3 for a house) in daylight (07:00–19:00); nobody crosses the county at night. On reaching
  the base the Guard takes them in, and HQ becomes their home. Anyone already on the way at dusk keeps
  going. If the soldiers fall below 8 later,
  `base_fell` is logged, but people who heard the message still come.
- **Airlift** (day 7, 12:00): if the base holds, one helicopter lifts 12 civilians off it, children
  first, then the most injured. They leave the map (ABSENT).
- **Seeing:** people see 35 m by day and 12 m by night, in the same space and on the same floor.
  Windows let them see 6 m.
- **Fear:**
  - rises with nearby threats;
  - falls slowly when safe;
  - falls faster in company.

## Fighting

- **Guns:**
  - People who understand and are fighting shoot at the nearest visible zombie, up to 28 m by day or
    12 m by night.
  - Hit chance: 20% plus 6% per skill point, minus 10% at night. A hit is a head shot (put down), and
    every shot is loud.
  - Skilled people avoid shooting at very close range, because they've learned guns bring more of the dead.
- **Melee:** fighters and helpers can put down a zombie that grabs someone. The chance grows with
  skill, a weapon (+15%) and each helper (+12%).
- **Dogs** can't destroy a brain. A dog that meets a zombie holds it off for 20–60 s 25% of the time.
  Otherwise the dog dies.
- **Cars:**
  - Cars knock down the dead they hit, and the dead get up again. Only a hard hit (over 36 km/h)
    crushes the skull, 15% of the time, and not during the first 48 hours.
  - In a panic, cars can hit the living, who die and then get up.
  - Stopped cars get swarmed (see Breaking in).

## Floors

- Apartments, the hospital and flats have several floors. Houses count as one storey.
- At night, residents are on their own floor. The dead climb the stairs toward the living in the same
  building, about one floor every 3 minutes.
- Seeing and grabbing happen only on the same floor.

## Sound

- Each sound has a loudness at 1 m. It falls by 20·log10(distance). Each wall costs 15 dB, and the
  earth over a bunker another 25 dB, whichever side of it the sound is on.
- A sound is heard where it beats the background noise: 45 dB by day, 30 dB at night. So a gunshot
  carries about 5× farther at night.
- **Loudness:**

  | Sound | dB at 1 m |
  |---|---|
  | Crash | 118 |
  | Rifle | 112 |
  | Siren | 110 |
  | Pistol | 102 |
  | Car alarm | 98 |
  | Glass break | 90 |
  | Scream | 88 |
  | Generator (all day and night) | 82 |
  | Door bash | 80 |
  | Running feet | 58 |

- The dead go to sound. For the living, a sound may raise awareness, but most people dismiss a single bang.

## Cars and traffic

- Every household car is parked where the renderer draws it.
- People who leave walk to their car (within 60 m), wait for family, and drive along the roads to a way out.
- Cars honk when stuck and are abandoned after 15 minutes in a jam.
- Car alarms go off when the dead bump parked cars.
- Through traffic runs on the highway until the county knows. Some refugees arrive by car.

## Food, water and power

The numbers are in `SCENARIO["supplies"]` and the code is in [sim/supplies.py](sim/supplies.py).

**Power and taps**
- **The grid fails** between day 5 and day 9. **The taps run dry** between day 6 and day 10, once the
  water tower is empty and the pumps have no power. The exact hour is fixed by the seed.
- **Generators** are at the hospital, the police and fire stations, the prepper bunkers, the army base
  and half the farms.
  - While they have fuel and someone inside to run them, they keep the lights, the fridge and a
    farm's well pump going.
  - Fuel lasts 1–3 days, 3–5 days at the hospital, 4–10 days in bunkers and 2–3 weeks at the base.
  - **Generators are loud** (82 dB, all day and all night). The dead hear them like any other sound,
    so every running generator draws them in.
- **Lights:** with no power, windows go dark. Only generators and cooking fires still light a window
  at night.

**Water**
- Everyone drinks **3 L a day** from the building they're in. While the taps run, or a well has
  power, water is free.
- **Each building holds water:**

  | Building | Water |
  |---|---|
  | Every home | 4–12 L of bottles per person |
  | House | plus a 150 L water-heater tank per household |
  | Farmhouse | plus a 200 L tank per household |
  | Flat | plus a 60 L tank per household |
  | Store | 3,000–6,000 L |
  | Hospital | 2,000–4,000 L |
  | Army base | 6,000–12,000 L |

- **Rationing** (from day 3, once deliveries have stopped): when a building has less than 3 days of water, people drink half and slowly grow
  thirsty.
- **Thirst:** with no water, thirst grows by a day each day. After **3.5 days without water** a
  person dies, and gets up.
- **Supply runs** pick up water as well as food, from other buildings' bottles or a dead
  neighbour's water heater.
- **Carrying it home:** food and water from a supply run, the river or a shop reach the house only
  when the carrier does; die on the way and it's lost. Anyone carrying heads straight home (only
  fleeing, fighting or freezing interrupts them). Thirsty carriers drink from their own jugs first.
- **The river:** when no building nearby has water, the capable go to the river with jugs, 20 L a
  trip, to one of 8 spots on the banks.
  - River water must be boiled. If anyone in the building has skill 4 or more, or medic skill 5 or
    more, they boil it. The fire lights the window at night, and that draws the dead.
  - If nobody can boil it, drinking it makes people **sick** for 3–7 days, half that with a medic.
  - Sickness kills now and then, but only the very young and the very old.

**Food**
- Each building has food measured in person-days: a home 5–14 per person, a store 1,500–3,000, the
  army base 6,000–9,000.
- **Panic buying, days 1–3:**
  - Once a household hears the rumour, its errand-runner (its first adult aged 18–70) walks to the
    nearest open shop. That's the store, pharmacy, bakery or diner from 07:00 to 22:00, or the gas
    station at any hour.
  - They go if home holds less than 10 days of food per person, and they don't go with the dead in sight.
  - They queue for 5–15 minutes, then carry home up to 4 days of food per family member (20 at most)
    and 12 L of water per family member (40 L at most).
  - They make more trips until home is stocked or the shelves are empty, so shops crowd on the
    first mornings.
- **Spoiling:** 4 hours after the power goes, perishables go off wherever there's no generator. That's
  35% of a home's food, 30% of a store's and 60–70% of a diner's or bakery's.
- **Eating:** every hour, the people in a building eat 1/24 of a day each.
  - From day 3, with less than 3 days left, they eat half portions. Hunger then grows slowly.
  - With nothing left, hunger grows by a day each day. After **21 days** without food a person dies,
    and gets up.

**Weakness**
- Hunger (up to −25% over 2 weeks), thirst (up to −50% over 3 days) and sickness (−35%) make people
  slower when sprinting, worse at breaking free when grabbed, and quicker to lose their nerve.

## Rules for running it

- Keep `--seed 7`. Replays must match the run exactly.
- After any change in `sim/`, run `python -I sim/test_replay.py`, and
  `python -I sim/test_replay.py runs/<run>` on a finished run.
- Run one heavy job at a time: the simulation or Blender, never both, on a 16 GB machine.
- Never delete `runs/` or `renders/` without asking.

## Pausing and resuming a run

- `python sim/engine.py --save --out runs/X` asks the run writing to `runs/X` to save and stop. It
  checks once a sim minute, then writes a checkpoint and exits.
- `python sim/engine.py --resume --days 100 --out runs/X` continues from the newest checkpoint. It
  first cuts `stats.csv`, `events.jsonl` and `sounds.jsonl` back to that moment, so nothing is doubled.
  The result is byte-identical to a run that never stopped.
- A killed run (crash, closed window, `TaskStop`) can be resumed the same way. It loses at most the
  last sim hour, which gets re-simulated.
- A finished run saves its end state, so raising `--days` with `--resume` extends it.
- `--live` writes `live.json` (everyone's position, state and floor) every 2 sim minutes for `live3d.html` and `map.html`. It doesn't change the run.
