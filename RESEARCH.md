# Research notes: how a zombie outbreak should behave

What we read, what it says, and what the simulation does with it. The rules themselves are in
[RULES.md](RULES.md). Sources are at the bottom. Fiction is fiction: where fiction and real-world
research disagree, we use the real research for how *people* behave and the fiction for how *the dead*
behave.

## 1. How a bite works (the fiction everyone knows)

| Source | Rule | What we use |
|---|---|---|
| Romero films (*Night/Dawn/Day of the Dead*) | Anyone who dies gets up again, whatever killed them. Only destroying the brain stops it. | **Yes.** Every human death turns into a zombie unless the brain is destroyed (a gunshot or blow to the head). |
| *The Walking Dead* | Everyone is already infected. A bite kills you by fever and infection, and then you turn. Some critics sum it up as "you die, you turn". | Yes: the bite gives a fever and kills you, and death is what turns you. |
| Max Brooks, *Zombie Survival Guide* / *World War Z* | Bite → fever → death → reanimation. The dead don't sleep or tire, can't use tools, and moan, which draws others. They rot slowly (fan sources say years). | No tools (doors must be bashed), no tiring, hordes follow each other. Rot is slowed down for a 100-day story. |
| Most films | Time from bite to turning depends on where the bite is: a neck bite turns you in minutes, a hand bite can take a day. | `turn_hours` per bite site (neck 0.1–0.6 h … hand 6–30 h). |
| *Walking Dead*, many films | Cutting off a bitten limb fast enough can stop it. | Amputation by a medic who knows what a bite means. |

**The question "why are people dying instead of turning?"** In run ep1, they weren't. By day 5,
2,418 people had turned, and 1,992 of those zombies had been put down. Only 14 people died without
turning (amputation blood loss, car hits, and the infected shot on discovery). The HUD showed put-down
zombies as "DEAD", which read as if people were dying. Following the Romero rule, we now:
- make people killed by amputation shock or a car get up again (only a shot to the head keeps a body down);
- call the HUD counter **PUT DOWN**, which is what it counts.

## 2. How an outbreak spreads (the maths)

- **Munz et al. 2009, "When zombies attack!"**: a basic SZR model with Susceptible, Zombie and
  Removed groups. The removed can get up again. They also tried quarantine and a cure. Without fast,
  hard action, zombies take over everyone. Later papers found their published code had errors, so we
  don't copy their numbers.
- **Alemi, Bierbaum, Myers, Sethna 2015, "You can run, you can hide"** (Cornell):
  - The key number is **α = kill rate ÷ bite rate**. If α < 1, zombies win in a well-mixed town. If
    α > 1, humans can win.
  - From fitting films, they estimate α ≈ 0.8, so humans lose, slowly.
  - Even when zombies win, about α (80%) of single-bite outbreaks die out on their own early on. Lucky
    starts matter.
  - **Density is everything.** A zombie in a 5,000-person block is 100 times as dangerous as one in a
    50-person block. Flats burn first, while farms and isolated places last.
  - Simulating the whole US, most of it fell within weeks, while remote areas (Montana, Nevada) were
    still clear at four months.
  - In space, the outbreak moves as a front. It slows where people are sparse.

**Our ep1 for comparison:** about 2,050 zombies put down for about 2,418 turned by day 5, so α ≈ 0.85.
That is close to the films' 0.8: humans lose, but slowly, which suits a 100-day story. Watch it: if α
drifts above 1, the town wins and the video ends early. If it falls far below 1, the town dies in a week.

## 3. How people actually behave in a disaster (real research)

- **Panic is a myth.** Disaster sociologists (Quarantelli, Dynes, the Disaster Research Center,
  University of Delaware) found decades ago that mass panic is rare. Most people behave calmly and
  **help each other**: prosocial behaviour dominates the emergency period.
- **People ignore the first warning (normalcy bias).** They look for confirmation, phone family and
  "mill" before acting. Official warnings aren't accepted automatically, and many people won't join an
  organised evacuation.
- **Families gather before they flee** (Mawson 2005, "attachment" model). People move *toward* the
  people they love, and only then away from danger.
- **Fire studies:** most occupants behave adaptively, and are often described as calm and business-like.

What the sim does with it:
- A rumour mostly makes people phone home; seeing it sends them out.
- Families gather before evacuating.
- People help a "sick, bleeding person" before anyone understands what is happening.
- Panic ("frozen") happens only when fear beats a person's nerve, and it is rare.

## 4. Breaking in (timings)

There is no good public study on kicking in a door. Security-industry sources say a strong kick or
crowbar opens a weak residential door in **30 s – 2 min**. That is one trained, determined person
with a tool. Zombies have no tools and push with their bodies, so we make them slower and dependent on
numbers:

| Barrier | Minimum crowd | Time with that crowd | Full crowd (12) |
|---|---|---|---|
| House door | 6 | ~12 min | ~6 min |
| Shop door | 6 | ~20 min | ~10 min |
| Plate-glass shop window | 10 | ~6 min | ~5 min |
| Car window | 6 | ~7 min | ~4 min |
| Military compound gate | 6 | ~2 h | ~1 h |

Fewer than the minimum crowd only rattle the door (10% force). Glass ignores them completely.
Barricading by the people inside adds hp, but it works at only 30% efficiency once a crowd is pushing.

## 5. What other simulators found

- **DeadOS** (indie outbreak simulator, up to 25,000 people): one lone zombie usually fails. People run
  away, and the police turn up. Outbreaks need several seeds. Armed civilians survive far more often.
  *We seed four bitten people, hiding it for different reasons, in different parts of town.*
- **Project Zomboid / State of Decay** (games set in small US towns): power and water fail within
  weeks, noise draws hordes, and supply runs are what kill people. *Our sim has food per building,
  scavenging and sound-driven hordes.*

## 6. Food, water and power

**What we found:**
- **Water:**
  - A person needs about 3–4 L a day. The common preparedness guideline is a gallon, 3.8 L.
  - People survive about **3 days without water**, but **about 3 weeks without food**.
- **Fridges:** USDA says a closed fridge keeps food safe for **about 4 hours** after the power goes.
  A freezer lasts longer, and canned and dry food keeps for months.
- **Town water:**
  - The taps keep running while the water tower holds and the pumps' backup generators have fuel.
    That lasts from hours to days, depending on the town.
  - In Kula, Hawaii, a multi-day power cut lost the town its water pressure, and bacteria got into the
    pipes.
- **Dirty water:** it causes stomach illness that weakens far more people than it kills. The very
  young and the very old are most at risk.
- **Generators:** they're loud, and they need fuel. They're required at hospitals, which keep days of
  fuel on site.

**What the sim does with it:** see "Food, water and power" in [RULES.md](RULES.md). In short:
- the grid fails between day 5 and day 9, and the taps between day 6 and day 10;
- generators roar, and the dead come to them;
- people drink 3 L a day, die after 3.5 days without water, and go to the river once it's gone;
- unboiled river water makes them sick, and boiling it needs a fire that lights the window;
- fridge food spoils, shelves empty on days 1–3, and people ration when supplies run low.

## 7. Ideas from this research not built yet

- **Fuel runs:** a supply run to the gas station for generator diesel.
- **Seasonal rot**: the dead slow down faster in summer heat.
- **A small chance an outbreak dies out early** (Alemi): useful for a "what if" episode.

## Sources
- USDA FSIS, *Keep your food safe during emergencies* — https://www.fsis.usda.gov/food-safety/safe-food-handling-and-preparation/emergencies/keep-your-food-safe-during-emergencies
- FoodSafety.gov, power outages — https://www.foodsafety.gov/blog/avoid-foodborne-illness-during-temporary-power-outages
- ASPR TRACIE, utility failure: water — https://files.asprtracie.hhs.gov/documents/utility-failure-tip-sheet-water.pdf
- NJ DEP, water supply guidance on power failures — https://nj.gov/dep/watersupply/pdf/guidance-ap.pdf
- Kula, Hawaii: water pressure lost in a multi-day outage — https://www.aol.com/news/kula-needed-water-stop-wildfire-133744924.html

- Munz, Hudea, Imad, Smith? (2009; the question mark is really part of his name), *When zombies attack!: Mathematical modelling of an outbreak of zombie infection* — lecture notes: https://www.math.upenn.edu/~ted/210S20/CourseNotes/Zombies.pdf ; follow-up: https://arxiv.org/pdf/2207.12195
- Alemi, Bierbaum, Myers, Sethna (2015), *You Can Run, You Can Hide: The Epidemiology and Statistical Mechanics of Zombies*, Phys. Rev. E 92, 052801 — https://arxiv.org/abs/1503.01104 (html: https://ar5iv.arxiv.org/html/1503.01104)
- Cornell press coverage: https://www.sciencedaily.com/releases/2015/02/150227112753.htm
- Quarantelli and the Disaster Research Center, University of Delaware — https://udspace.udel.edu/server/api/core/bitstreams/79b0fca6-7511-4bba-ac86-7e8455e0f672/content
- Disaster myths review (Cambridge CSAP) — https://www.csap.cam.ac.uk/media/uploads/files/1/10.1111-jasp.12176-disaster-myths-as-published-early-view.pdf
- Mawson (2005), *Understanding mass panic and other collective responses to threat and disaster* — https://www.csap.cam.ac.uk/media/uploads/files/1/mawson-2005-emotional-attachments.pdf
- Human response to disasters (overview) — https://www.wikipedia.org/wiki/Human_response_to_disasters
- Romero's Living Dead rules — https://en.wikipedia.com/wiki/Dead_Series ; https://zombie.fandom.com/wiki/Romero_zombies?oldid=3539
- "The Komodo Dead: What Really Kills in The Walking Dead", Scientific American — https://www.scientificamerican.com/blog/guest-blog/the-komodo-dead-what-really-kills-in-the-walking-dead/
- *The Zombie Survival Guide* — https://www.wikipedia.org/wiki/The_Zombie_Survival_Guide ; https://tvtropes.org/pmwiki/pmwiki.php/Literature/TheZombieSurvivalGuide
- Door forced-entry estimate (security blog, rough) — https://www.blog.heykangaroo.com/blog/the-clock-is-ticking-how-long-does-it-really-take-to-break-into-a-house
- DeadOS write-up, PC Gamer — https://www.pcgamer.com/games/horror/i-tried-to-create-the-perfect-zombie-apocalypse-in-this-intensely-detailed-outbreak-simulator-and-sorry-slow-zombie-fans-fast-zombies-are-just-better/
- Open University summary of zombie maths — https://www.open.edu/openlearn/course/view.php?id=11740
