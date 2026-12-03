# Reference Ecology Simulation

A deterministic, engine-independent Python reference model for validating LIVING ATLAS behavior contracts before porting them into Unreal Engine 5. It is **not** the production game runtime and is not a scientifically validated ecological model.

## Run

Requires Python 3.11+ and no third-party dependencies.

```bash
cd simulation/reference_ecology
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m living_atlas.cli --minutes 180 --seed 17 --interaction greeting

# One-command run on macOS / Linux (tests + seeded world + interaction)
bash scripts/run_reference_demo.sh

# Windows PowerShell
.\scripts\run_reference_demo.ps1
```

## Implemented in this reference slice
- Individual hunger, thirst, energy, fatigue, stress, fear, warmth and reproductive-drive needs.
- Data-driven foraging against diet-matched resource patches, with seasonal yield modifiers and resource depletion / slow regrowth.
- Sleep and rest shaped by fatigue and species day/night preference.
- Juvenile follow / reunite behavior and parent-offspring kin recognition.
- Familiar greetings versus unfamiliar first-meeting assessment.
- Pair-event de-duplication within a simulation tick.
- Threat detection and prey flee response.
- Predator stalking, needs-driven attack resolution, hunt success / injury / failure outcomes.
- Resource-pressure territorial warning displays and dominance conflict / retreat, with explicit cause text and pair cooldowns.
- Courtship and birth (test-scoped): opposite-sex adults in breeding season can court; offspring are created with parent IDs and a guardian when forage stocks are not critically low.
- Seasonal calendar progression that changes forage yield, rest recovery, breeding drive and geothermal affinity pressure.
- Food and freshwater consumption with resource depletion.
- Geothermal spring seeking, capacity limit, waiting, warmth relief and rest.
- Seeded deterministic stepping, JSON snapshot / restore and offline catch-up.
- Paired interaction coordinator with greeting / play / grooming / warning / conflict / courtship phases, participant locks, consent checks, interruption handling and active-state serialization.

## Explicit limitations
- Movement is 2D point navigation, not UE5 locomotion, collision or IK.
- Social / conflict / courtship results are event and state contracts, not synchronized skeletal animations.
- Gestation length, nests/eggs, aging mortality curves, migration routes, vegetation carrying-capacity balance and long-run population stability are not fully modeled.
- Birth is an immediate reference event after successful courtship, not a multi-stage pregnancy / incubation system.
- The rules are simplified decision scaffolding, not a validated natural science model.
- This package is not the playable browser app and is not a production Unreal Engine 5 runtime.

## UE5 porting rule
Use this code as an executable behavior reference and test oracle. Port stable data and event semantics into UE5 C++ / StateTree / animation systems. Do not port its 2D movement as final creature locomotion.
