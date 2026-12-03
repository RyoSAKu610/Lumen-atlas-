# Reference Simulation: What It Proves and What It Does Not

The Python reference model is an executable contract for early systems design. It is intentionally small and dependency-free so contributors can run deterministic scenarios before the production Unreal Engine 5 runtime exists.

## Verified behaviors in the living-ecology continuation
- Species profiles are loaded from a JSON catalog, including forage, sleep, breeding-season and territory-cooldown parameters.
- Individual agents maintain needs (including fatigue and reproductive drive), relationship values, memories and guardian links.
- Hungry individuals seek and consume diet-matched resources; forage yield varies by season and species efficiency.
- Sleep / rest responds to time of day (diurnal vs nocturnal preference) and fatigue, with seasonal recovery modifiers.
- A familiar pair greets once per tick; unfamiliar peers assess one another.
- Parent / offspring kinship is recognized from parent IDs; newborns created by courtship inherit parents and a guardian.
- Courtship requires breeding season, opposite-sex adults, familiarity and adequate condition; birth is deferred when forage is critically scarce.
- A dependent juvenile moves toward a separated guardian.
- Prey flees when it detects a nearby predator.
- Hungry predators stalk prey and resolve success / injury / failure outcomes.
- Territorial challenges require resource pressure or high hunger; they may resolve as warning displays or dominance conflict with retreat, record a cause, and apply a pair cooldown.
- Cold-sensitive species seek geothermal pools, and pool occupancy is capacity-limited.
- The calendar can advance seasons; season changes affect forage, rest and breeding pressure.
- Seeded simulation, JSON snapshot / restore and offline catch-up are deterministic in tested scenarios.
- A paired interaction coordinator owns greeting / play / grooming / warning / conflict / courtship phase sequences, participant locks, consent checks, interruption and recovery; active coordinator state can be serialized.

## Current automated test list
See `simulation/reference_ecology/tests/test_ecosystem.py`. Tests assert state changes and event outputs, not only function return values. Latest local count: **28** scenario tests.

## Not yet verified / not implemented
- No Unreal Engine project or C++ runtime is included in this reference package.
- 2D point movement is a behavior test harness, not UE locomotion, collision, navigation mesh or IK.
- The coordinator does not yet call UE5 Animation Blueprints, sync markers, root motion, IK or physical contact; current action strings and events are only the reference interface.
- The simple conflict resolver models escalation and retreat, not physical strike animation, detailed damage, injury recovery or tactical combat.
- Gestation / egg incubation timelines, nest sites, aging mortality, migration, full vegetation carrying capacity and multi-year ecological stability are not complete systems here.
- Long-duration ecological stability and hundreds-of-agents performance have not been validated.
- The playable browser app PRs (#22 / #23) are a separate client path; this package remains the Python behavior oracle.

## Porting sequence to UE5
1. Adopt stable IDs and data fields from the species / individual models.
2. Port motivation evaluation into Utility AI and execution into StateTree.
3. Port interaction events into the interaction coordinator using docs/INTERACTION_CONTRACT.md.
4. Replace point movement with NavMesh / custom movement, skeletal animation, IK and physical contacts.
5. Port persistence to versioned save snapshots + event journal.
6. Re-run scenario tests in-engine; passing Python tests is not evidence that UE5 has passed.
