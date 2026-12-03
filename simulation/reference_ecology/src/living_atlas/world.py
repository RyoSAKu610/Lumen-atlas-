from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import math
import random
from pathlib import Path
from typing import Any


SEASON_ORDER = ("spring", "summer", "autumn", "winter")
MINUTES_PER_DAY = 1440
DAYS_PER_SEASON = 90


@dataclass(frozen=True)
class Species:
    species_id: str
    name: str
    trophic_role: str
    diet: tuple[str, ...]
    preferred_temp_c: float
    cold_tolerance_c: float
    hot_tolerance_c: float
    sociality: float
    territoriality: float
    speed: float
    aggression: float
    warm_spring_affinity: float
    forage_efficiency: float = 1.0
    hunger_seek_threshold: float = 35.0
    rest_recovery: float = 2.5
    sleep_recovery: float = 5.0
    diurnal: bool = True
    breeding_seasons: tuple[str, ...] = ("spring", "summer")
    courtship_familiarity: float = 0.55
    reproductive_drive_rate: float = 0.04
    territory_cooldown_minutes: int = 120
    max_dependent_offspring: int = 2
    birth_interval_ticks: int = 36


@dataclass
class Individual:
    individual_id: str
    species_id: str
    age_days: int
    sex: str
    x: float
    y: float
    hunger: float = 20
    thirst: float = 15
    energy: float = 85
    fatigue: float = 15
    stress: float = 5
    health: float = 100
    fear: float = 0
    warmth_need: float = 0
    reproductive_drive: float = 0
    life_stage: str = "adult"
    parent_ids: list[str] = field(default_factory=list)
    guardian_id: str | None = None
    relationships: dict[str, float] = field(default_factory=dict)
    memories: list[str] = field(default_factory=list)
    current_action: str = "idle"
    alive: bool = True
    last_birth_tick: int = -10_000

    def clamp(self) -> None:
        for key in (
            "hunger", "thirst", "energy", "fatigue", "stress", "health",
            "fear", "warmth_need", "reproductive_drive",
        ):
            setattr(self, key, max(0.0, min(100.0, float(getattr(self, key)))))


@dataclass
class ResourcePatch:
    patch_id: str
    kind: str
    x: float
    y: float
    amount: float
    capacity: float
    temperature_c: float = 12
    radius: float = 4


@dataclass
class Event:
    tick: int
    time_minutes: int
    kind: str
    participants: list[str]
    detail: str


@dataclass
class World:
    seed: int
    ambient_temp_c: float
    season: str
    weather: str
    species: dict[str, Species]
    individuals: dict[str, Individual]
    resources: dict[str, ResourcePatch]
    tick: int = 0
    time_minutes: int = 480
    day_index: int = 0
    calendar_origin_season: str = ""
    events: list[Event] = field(default_factory=list)
    territory_cooldowns: dict[str, int] = field(default_factory=dict)
    _rng: random.Random = field(init=False, repr=False)
    _handled_pairs: set[tuple[str, str]] = field(init=False, repr=False, default_factory=set)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        if self.season not in SEASON_ORDER:
            raise ValueError(f"unsupported season: {self.season}")
        if not self.calendar_origin_season:
            self.calendar_origin_season = self.season
        if self.calendar_origin_season not in SEASON_ORDER:
            raise ValueError(f"unsupported calendar_origin_season: {self.calendar_origin_season}")

    def emit(self, kind: str, ids: list[str], detail: str) -> None:
        self.events.append(Event(self.tick, self.time_minutes, kind, ids, detail))

    @staticmethod
    def distance(a: Individual, b: Individual) -> float:
        return math.hypot(a.x - b.x, a.y - b.y)

    def _move(self, c: Individual, x: float, y: float, speed: float) -> None:
        dx, dy = x - c.x, y - c.y
        d = math.hypot(dx, dy)
        if d > 0.001:
            step = min(d, max(0.05, speed) * 0.25)
            c.x += dx / d * step
            c.y += dy / d * step

    def _resource(self, c: Individual, kinds: set[str]) -> ResourcePatch | None:
        preferred = [p for p in self.resources.values() if p.kind in kinds and p.amount > 0]
        return min(preferred, key=lambda p: math.hypot(p.x - c.x, p.y - c.y), default=None)

    def _preferred_food(self, c: Individual, profile: Species) -> ResourcePatch | None:
        # Prefer earlier diet entries when equally near; distance still dominates.
        candidates = [p for p in self.resources.values() if p.kind in profile.diet and p.amount > 0]
        if not candidates:
            return None
        diet_rank = {kind: index for index, kind in enumerate(profile.diet)}

        def score(patch: ResourcePatch) -> tuple[float, int]:
            return (math.hypot(patch.x - c.x, patch.y - c.y), diet_rank.get(patch.kind, 99))

        return min(candidates, key=score)

    @staticmethod
    def _remember(c: Individual, note: str) -> None:
        c.memories = (c.memories + [note])[-20:]

    def _is_night(self) -> bool:
        return self.time_minutes >= 1200 or self.time_minutes < 360

    def _season_forage_factor(self) -> float:
        return {
            "spring": 1.15,
            "summer": 1.05,
            "autumn": 0.95,
            "winter": 0.7,
        }[self.season]

    def _season_rest_factor(self) -> float:
        return {
            "spring": 1.0,
            "summer": 0.95,
            "autumn": 1.05,
            "winter": 1.2,
        }[self.season]

    def _season_temp_bias(self) -> float:
        return {
            "spring": 4.0,
            "summer": 10.0,
            "autumn": 2.0,
            "winter": -6.0,
        }[self.season]

    def _season_regrowth_factor(self) -> float:
        return {
            "spring": 1.4,
            "summer": 1.1,
            "autumn": 0.8,
            "winter": 0.35,
        }[self.season]

    def _breeding_drive_factor(self) -> float:
        return {
            "spring": 1.6,
            "summer": 1.2,
            "autumn": 0.4,
            "winter": 0.15,
        }[self.season]

    def _pair_key(self, a_id: str, b_id: str) -> str:
        left, right = sorted((a_id, b_id))
        return f"{left}|{right}"

    def _dependent_count(self, parent_id: str) -> int:
        return sum(
            1
            for child in self.individuals.values()
            if child.alive
            and parent_id in child.parent_ids
            and child.life_stage in ("newborn", "juvenile")
        )

    def _season_for_day(self, day_index: int) -> str:
        origin_index = SEASON_ORDER.index(self.calendar_origin_season)
        return SEASON_ORDER[(origin_index + day_index // DAYS_PER_SEASON) % len(SEASON_ORDER)]

    def _on_new_day(self) -> None:
        self.day_index += 1
        for creature in self.individuals.values():
            if not creature.alive:
                continue
            creature.age_days += 1
            if creature.life_stage == "newborn" and creature.age_days >= 20:
                creature.life_stage = "juvenile"
                self.emit(
                    "life_stage_changed",
                    [creature.individual_id],
                    "Newborn matured into a juvenile.",
                )
            elif creature.life_stage == "juvenile" and creature.age_days >= 180:
                creature.life_stage = "adult"
                creature.guardian_id = None
                self.emit(
                    "life_stage_changed",
                    [creature.individual_id],
                    "Juvenile matured into an adult and left guardian care.",
                )
        new_season = self._season_for_day(self.day_index)
        if new_season != self.season:
            self.season = new_season
            self.emit("season_changed", [], f"Season advanced to {self.season} on day {self.day_index}.")

    def _advance_calendar(self, minutes: int) -> None:
        total = self.time_minutes + minutes
        days_crossed = total // MINUTES_PER_DAY
        self.time_minutes = total % MINUTES_PER_DAY
        for _ in range(days_crossed):
            self._on_new_day()
        # Softly pull ambient temperature toward seasonal baseline.
        target = 12.0 + self._season_temp_bias()
        self.ambient_temp_c += (target - self.ambient_temp_c) * 0.02
        self.ambient_temp_c += (self._rng.random() - 0.5) * 0.12

    def _regrow_resources(self, minutes: int) -> None:
        factor = self._season_regrowth_factor() * minutes
        for patch in self.resources.values():
            if patch.kind in {"hot_spring", "freshwater"}:
                continue
            if patch.amount >= patch.capacity:
                continue
            growth = min(patch.capacity - patch.amount, patch.capacity * 0.0015 * factor)
            patch.amount += growth

    def _flee_if_threatened(self, c: Individual, profile: Species) -> bool:
        if profile.trophic_role == "predator":
            return False
        threats = [
            p for p in self.individuals.values()
            if p.alive and p.individual_id != c.individual_id
            and self.species[p.species_id].trophic_role == "predator"
            and self.distance(c, p) < 9
        ]
        if not threats:
            c.fear = max(0, c.fear - 3)
            return False
        threat = min(threats, key=lambda p: self.distance(c, p))
        dx, dy = c.x - threat.x, c.y - threat.y
        d = max(0.001, math.hypot(dx, dy))
        c.x += dx / d * profile.speed * 0.8
        c.y += dy / d * profile.speed * 0.8
        c.fear = min(100, c.fear + 25)
        c.stress = min(100, c.stress + 12)
        c.fatigue = min(100, c.fatigue + 4)
        c.current_action = "flee"
        self._remember(c, f"avoided predator:{threat.individual_id}")
        self.emit(
            "prey_fled",
            [c.individual_id, threat.individual_id],
            "Threat detected; prey fled and recorded the encounter.",
        )
        return True

    def _predator_hunt(self, c: Individual, profile: Species) -> bool:
        if profile.trophic_role != "predator" or c.hunger < 55:
            return False
        prey = [
            p for p in self.individuals.values()
            if p.alive and p.individual_id != c.individual_id
            and self.species[p.species_id].trophic_role in ("herbivore", "omnivore")
            and p.life_stage != "newborn"
            and self.distance(c, p) < 16
        ]
        if not prey:
            return False
        target = min(prey, key=lambda p: self.distance(c, p))
        self._move(c, target.x, target.y, profile.speed * 0.45)
        c.current_action = "stalk"
        c.fatigue = min(100, c.fatigue + 2)
        if self.distance(c, target) <= 2:
            prey_profile = self.species[target.species_id]
            escape = prey_profile.speed + target.fear * 0.025 + target.energy * 0.01
            attack = profile.speed * 0.55 + profile.aggression * 0.25 + self._rng.random() * 0.5
            if attack > escape:
                target.health = max(0, target.health - 45)
                target.stress = min(100, target.stress + 40)
                if target.health == 0:
                    target.alive = False
                    c.hunger = max(0, c.hunger - 65)
                    self.emit(
                        "hunt_success",
                        [c.individual_id, target.individual_id],
                        "Hunt succeeded; prey died and predator fed.",
                    )
                else:
                    self.emit(
                        "hunt_injured_prey",
                        [c.individual_id, target.individual_id],
                        "Prey was injured but escaped.",
                    )
            else:
                target.fear = min(100, target.fear + 35)
                target.current_action = "flee"
                self.emit(
                    "hunt_failed",
                    [c.individual_id, target.individual_id],
                    "Prey escaped; predator gained no food.",
                )
            self._remember(c, f"hunt:{target.individual_id}")
            self._remember(target, f"predator:{c.individual_id}")
        return True

    def _territorial_conflict(self, c: Individual, profile: Species) -> bool:
        if profile.territoriality < 0.55:
            return False
        rivals = [
            p for p in self.individuals.values()
            if p.alive and p.individual_id != c.individual_id
            and p.species_id == c.species_id
            and p.life_stage == "adult"
            and self.distance(c, p) <= 1.6
        ]
        if not rivals:
            return False
        rival = min(rivals, key=lambda p: self.distance(c, p))
        pair = tuple(sorted((c.individual_id, rival.individual_id)))
        pair_key = self._pair_key(c.individual_id, rival.individual_id)
        cooldown_until = self.territory_cooldowns.get(pair_key, -1)
        if self.tick < cooldown_until:
            return False
        if pair in self._handled_pairs:
            c.current_action = rival.current_action if rival.current_action != "idle" else "socialized"
            return True
        scarce_patch = next(
            (
                p for p in self.resources.values()
                if p.kind in profile.diet
                and p.amount <= p.capacity * 0.25
                and math.hypot(p.x - c.x, p.y - c.y) <= p.radius + 1
            ),
            None,
        )
        high_hunger = c.hunger >= 70 or rival.hunger >= 70
        if scarce_patch is None and not high_hunger:
            return False
        cause = (
            f"scarce_resource:{scarce_patch.patch_id}"
            if scarce_patch is not None
            else "high_hunger"
        )
        self._handled_pairs.add(pair)
        cooldown_ticks = max(1, int(profile.territory_cooldown_minutes // 10))
        self.territory_cooldowns[pair_key] = self.tick + cooldown_ticks
        score = lambda p: (
            profile.aggression * 0.45
            + profile.territoriality * 0.35
            + p.energy * 0.002
            + p.health * 0.001
        )
        a_score, b_score = score(c), score(rival)
        if abs(a_score - b_score) < 0.08:
            c.current_action = rival.current_action = "display"
            c.stress = min(100, c.stress + 3)
            rival.stress = min(100, rival.stress + 3)
            self.emit(
                "territorial_display",
                [c.individual_id, rival.individual_id],
                f"Warning displays resolved the challenge without physical contact; cause={cause}; cooldown_ticks={cooldown_ticks}.",
            )
            return True
        winner, loser = (c, rival) if a_score > b_score else (rival, c)
        winner.current_action, loser.current_action = "fight", "retreat"
        loser.health = max(0, loser.health - 8)
        loser.fear = min(100, loser.fear + 18)
        loser.stress = min(100, loser.stress + 16)
        winner.fatigue = min(100, winner.fatigue + 6)
        loser.fatigue = min(100, loser.fatigue + 8)
        dx, dy = loser.x - winner.x, loser.y - winner.y
        d = max(0.001, math.hypot(dx, dy))
        loser.x += dx / d * 1.5
        loser.y += dy / d * 1.5
        self._remember(winner, f"dominance:won:{loser.individual_id}")
        self._remember(loser, f"dominance:lost:{winner.individual_id}")
        self.emit(
            "dominance_conflict",
            [winner.individual_id, loser.individual_id],
            f"Resource-driven challenge ended in retreat; cause={cause}; cooldown_ticks={cooldown_ticks}.",
        )
        return True

    def _social_encounter(self, c: Individual, profile: Species) -> bool:
        if profile.sociality < 0.35:
            return False
        peers = [
            p for p in self.individuals.values()
            if p.alive and p.individual_id != c.individual_id
            and p.species_id == c.species_id
            and self.distance(c, p) <= 2.2
        ]
        if not peers:
            return False
        partner = min(peers, key=lambda p: self.distance(c, p))
        pair = tuple(sorted((c.individual_id, partner.individual_id)))
        if pair in self._handled_pairs:
            c.current_action = partner.current_action if partner.current_action != "idle" else "socialized"
            return True
        self._handled_pairs.add(pair)
        familiarity = max(
            c.relationships.get(partner.individual_id, 0),
            partner.relationships.get(c.individual_id, 0),
        )
        if partner.individual_id in c.parent_ids or c.individual_id in partner.parent_ids:
            familiarity = max(familiarity, 0.9)
        if c.stress > 70 or partner.stress > 70:
            c.current_action = partner.current_action = "avoid"
            self.emit(
                "social_avoidance",
                list(pair),
                "High stress interrupted the approach; both individuals kept distance.",
            )
        elif familiarity >= 0.5:
            c.current_action = partner.current_action = "greet"
            c.relationships[partner.individual_id] = min(1, familiarity + 0.08)
            partner.relationships[c.individual_id] = min(1, familiarity + 0.08)
            c.stress = max(0, c.stress - 4)
            partner.stress = max(0, partner.stress - 4)
            self.emit(
                "familiar_greeting",
                list(pair),
                "Familiar individuals exchanged a calm greeting and increased reciprocal trust.",
            )
        else:
            c.current_action = partner.current_action = "assess"
            c.relationships[partner.individual_id] = max(0.05, familiarity + 0.03)
            partner.relationships[c.individual_id] = max(0.05, familiarity + 0.03)
            self.emit(
                "first_meeting",
                list(pair),
                "Unfamiliar individuals assessed each other before choosing whether to approach.",
            )
        return True

    def _courtship_and_breed(self, c: Individual, profile: Species) -> bool:
        if c.life_stage != "adult" or c.sex not in {"F", "M"}:
            return False
        if self.season not in profile.breeding_seasons:
            return False
        if c.reproductive_drive < 55 or c.energy < 45 or c.stress > 55 or c.hunger > 65 or c.fatigue > 70:
            return False
        if self.tick - c.last_birth_tick < profile.birth_interval_ticks:
            return False
        if self._dependent_count(c.individual_id) >= profile.max_dependent_offspring:
            return False
        partners = [
            p for p in self.individuals.values()
            if p.alive
            and p.individual_id != c.individual_id
            and p.species_id == c.species_id
            and p.life_stage == "adult"
            and p.sex in {"F", "M"}
            and p.sex != c.sex
            and p.reproductive_drive >= 45
            and p.energy >= 40
            and p.stress <= 55
            and self.distance(c, p) <= 2.4
            and self.tick - p.last_birth_tick >= profile.birth_interval_ticks
            and self._dependent_count(p.individual_id) < profile.max_dependent_offspring
        ]
        if not partners:
            return False
        partner = min(partners, key=lambda p: self.distance(c, p))
        pair = tuple(sorted((c.individual_id, partner.individual_id)))
        if pair in self._handled_pairs:
            return False
        familiarity = max(
            c.relationships.get(partner.individual_id, 0.0),
            partner.relationships.get(c.individual_id, 0.0),
        )
        if familiarity < profile.courtship_familiarity:
            return False
        self._handled_pairs.add(pair)
        c.current_action = partner.current_action = "courtship"
        c.relationships[partner.individual_id] = min(1.0, familiarity + 0.12)
        partner.relationships[c.individual_id] = min(1.0, familiarity + 0.12)
        c.reproductive_drive = max(0.0, c.reproductive_drive - 35)
        partner.reproductive_drive = max(0.0, partner.reproductive_drive - 35)
        self.emit(
            "courtship",
            list(pair),
            f"Paired courtship began in {self.season}; familiarity={familiarity:.2f}.",
        )
        mother = c if c.sex == "F" else partner
        father = partner if mother is c else c
        # Cap population growth: only birth when food stocks are not critically low.
        edible = [
            p for p in self.resources.values()
            if p.kind in profile.diet and p.amount > p.capacity * 0.2
        ]
        if not edible:
            self.emit(
                "courtship_deferred_birth",
                list(pair),
                "Courtship completed but birth deferred due to low forage availability.",
            )
            return True
        child_id = f"{mother.species_id}-kit-{self.tick:04d}-{len(self.individuals):03d}"
        while child_id in self.individuals:
            child_id = f"{child_id}x"
        child = Individual(
            individual_id=child_id,
            species_id=mother.species_id,
            age_days=0,
            sex="F" if self._rng.random() < 0.5 else "M",
            x=mother.x + 0.2,
            y=mother.y + 0.2,
            hunger=20,
            thirst=10,
            energy=90,
            fatigue=5,
            life_stage="newborn",
            parent_ids=[mother.individual_id, father.individual_id],
            guardian_id=mother.individual_id,
            relationships={mother.individual_id: 0.95, father.individual_id: 0.85},
        )
        self.individuals[child_id] = child
        mother.relationships[child_id] = 0.95
        father.relationships[child_id] = 0.85
        mother.last_birth_tick = father.last_birth_tick = self.tick
        mother.energy = max(0.0, mother.energy - 12)
        mother.fatigue = min(100.0, mother.fatigue + 10)
        self._remember(mother, f"offspring:{child_id}")
        self._remember(father, f"offspring:{child_id}")
        self._remember(child, f"parents:{mother.individual_id},{father.individual_id}")
        self.emit(
            "birth",
            [mother.individual_id, father.individual_id, child_id],
            f"Offspring {child_id} recognized parents; guardian={mother.individual_id}.",
        )
        return True

    def _hot_spring(self, c: Individual, profile: Species) -> bool:
        c.warmth_need = max(
            0,
            min(100, (profile.preferred_temp_c - self.ambient_temp_c) * 3 - c.energy * 0.08),
        )
        winter_boost = 8 if self.season == "winter" else 0
        if profile.warm_spring_affinity < 0.45 or c.warmth_need + winter_boost < 20:
            return False
        pool = self._resource(c, {"hot_spring"})
        if pool is None or abs(pool.temperature_c - profile.preferred_temp_c) > profile.hot_tolerance_c:
            return False
        occupants = sum(
            1 for p in self.individuals.values()
            if p.alive and p.current_action == "soak"
            and math.hypot(p.x - pool.x, p.y - pool.y) <= pool.radius
        )
        if occupants >= int(pool.capacity):
            c.current_action = "wait_spring"
            c.stress = min(100, c.stress + 2)
            self.emit(
                "spring_wait",
                [c.individual_id],
                "Preferred geothermal pool is full; individual waited nearby.",
            )
            return True
        self._move(c, pool.x, pool.y, profile.speed)
        if math.hypot(c.x - pool.x, c.y - pool.y) <= pool.radius:
            c.current_action = "soak"
            c.energy = min(100, c.energy + 4)
            c.fatigue = max(0, c.fatigue - 3)
            c.stress = max(0, c.stress - 5)
            c.warmth_need = max(0, c.warmth_need - 25)
            self.emit(
                "hot_spring_use",
                [c.individual_id],
                f"Individual used geothermal pool {pool.patch_id} for warmth and rest.",
            )
        else:
            c.current_action = "seek_spring"
        return True

    def _satisfy_needs(self, c: Individual, profile: Species) -> bool:
        if c.thirst >= 35:
            patch = self._resource(c, {"freshwater"})
            if patch:
                self._move(c, patch.x, patch.y, profile.speed)
                if math.hypot(c.x - patch.x, c.y - patch.y) <= patch.radius:
                    used = min(3, patch.amount)
                    patch.amount -= used
                    c.thirst = max(0, c.thirst - 35)
                    c.current_action = "drink"
                    self.emit(
                        "drank",
                        [c.individual_id],
                        f"Drank at {patch.patch_id}; freshwater decreased by {used:.1f}.",
                    )
                else:
                    c.current_action = "seek_water"
                return True
        if c.hunger >= profile.hunger_seek_threshold:
            patch = self._preferred_food(c, profile)
            if patch:
                self._move(c, patch.x, patch.y, profile.speed)
                if math.hypot(c.x - patch.x, c.y - patch.y) <= patch.radius:
                    seasonal = self._season_forage_factor()
                    used = min(4.0 * profile.forage_efficiency, patch.amount)
                    relief = min(40.0, 30.0 * profile.forage_efficiency * seasonal)
                    patch.amount -= used
                    c.hunger = max(0, c.hunger - relief)
                    c.fatigue = min(100, c.fatigue + 1.5)
                    c.current_action = "forage"
                    self.emit(
                        "foraged",
                        [c.individual_id],
                        (
                            f"Fed at {patch.patch_id} ({patch.kind}); resource decreased by {used:.1f}; "
                            f"season={self.season}; efficiency={profile.forage_efficiency:.2f}."
                        ),
                    )
                else:
                    c.current_action = "seek_food"
                    self.emit(
                        "seek_food",
                        [c.individual_id],
                        f"Hungry individual moved toward {patch.patch_id} ({patch.kind}).",
                    )
                return True
        return False

    def _juvenile(self, c: Individual, profile: Species) -> bool:
        if c.life_stage not in ("newborn", "juvenile") or not c.guardian_id:
            return False
        guardian = self.individuals.get(c.guardian_id)
        if guardian is None or not guardian.alive:
            c.guardian_id = None
            c.stress = min(100, c.stress + 10)
            return False
        if self.distance(c, guardian) > 3:
            self._move(c, guardian.x, guardian.y, profile.speed)
            c.current_action = "follow_guardian"
            self.emit(
                "juvenile_reunite",
                [c.individual_id, guardian.individual_id],
                "Dependent juvenile moved toward its guardian after separation.",
            )
            return True
        if c.energy > 55 and self._rng.random() < 0.2:
            c.current_action = "play_near_guardian"
            self.emit(
                "juvenile_play",
                [c.individual_id, guardian.individual_id],
                "Juvenile played near its guardian.",
            )
            return True
        return False

    def _rest_or_sleep(self, c: Individual, profile: Species) -> bool:
        night = self._is_night()
        in_preferred_sleep_window = (profile.diurnal and night) or ((not profile.diurnal) and not night)
        fatigued = c.fatigue >= 55 or c.energy < 25
        if not (in_preferred_sleep_window or fatigued):
            return False
        if in_preferred_sleep_window and (c.fatigue >= 18 or c.energy < 55 or night):
            recovery = profile.sleep_recovery * self._season_rest_factor()
            c.current_action = "sleep"
            c.energy = min(100, c.energy + recovery)
            c.fatigue = max(0, c.fatigue - recovery * 1.4)
            cause = "time_of_day" if in_preferred_sleep_window else "fatigue"
            if fatigued and in_preferred_sleep_window:
                cause = "time_of_day+fatigue"
            self.emit(
                "slept",
                [c.individual_id],
                f"Individual slept; cause={cause}; season={self.season}; recovery={recovery:.1f}.",
            )
            return True
        if fatigued:
            recovery = profile.rest_recovery * self._season_rest_factor()
            c.current_action = "rest"
            c.energy = min(100, c.energy + recovery)
            c.fatigue = max(0, c.fatigue - recovery)
            self.emit(
                "rested",
                [c.individual_id],
                f"Individual rested from fatigue; season={self.season}; recovery={recovery:.1f}.",
            )
            return True
        return False

    def step(self, minutes: int = 10) -> None:
        if minutes <= 0:
            raise ValueError("minutes must be positive")
        self.tick += 1
        self._handled_pairs.clear()
        self._advance_calendar(minutes)
        self._regrow_resources(minutes)
        for c in sorted(self.individuals.values(), key=lambda p: p.individual_id):
            if not c.alive:
                continue
            profile = self.species[c.species_id]
            c.hunger = min(100, c.hunger + minutes * 0.018)
            c.thirst = min(100, c.thirst + minutes * 0.012)
            active = c.current_action not in ("idle", "rest", "sleep", "soak")
            c.energy = max(0, c.energy - minutes * (0.004 if not active else 0.012))
            c.fatigue = min(100, c.fatigue + minutes * (0.015 if active else 0.004))
            if c.life_stage == "adult" and self.season in profile.breeding_seasons:
                c.reproductive_drive = min(
                    100,
                    c.reproductive_drive
                    + minutes * profile.reproductive_drive_rate * self._breeding_drive_factor(),
                )
            else:
                c.reproductive_drive = max(0, c.reproductive_drive - minutes * 0.01)
            c.health = max(
                0,
                c.health
                - (0.25 if c.hunger > 95 else 0)
                - (0.2 if c.thirst > 95 else 0)
                - (0.05 if c.fatigue > 95 else 0),
            )
            c.clamp()
            c.current_action = "idle"
            if self._juvenile(c, profile):
                continue
            if self._flee_if_threatened(c, profile):
                continue
            if self._predator_hunt(c, profile):
                continue
            if self._territorial_conflict(c, profile):
                continue
            if self._courtship_and_breed(c, profile):
                continue
            if self._social_encounter(c, profile):
                continue
            if self._hot_spring(c, profile):
                continue
            if self._satisfy_needs(c, profile):
                continue
            if self._rest_or_sleep(c, profile):
                continue
            c.current_action = "wander"
            c.x += (self._rng.random() - 0.5) * profile.speed * 0.12
            c.y += (self._rng.random() - 0.5) * profile.speed * 0.12
            c.fatigue = min(100, c.fatigue + 0.5)
            if c.health <= 0 and c.alive:
                c.alive = False
                self.emit("natural_death", [c.individual_id], "Individual died after prolonged unmet needs.")

    def advance_offline(self, elapsed_minutes: int, step_minutes: int = 10) -> None:
        if elapsed_minutes < 0:
            raise ValueError("elapsed_minutes cannot be negative")
        left = elapsed_minutes
        while left:
            amount = min(step_minutes, left)
            self.step(amount)
            left -= amount

    def to_dict(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "ambient_temp_c": self.ambient_temp_c,
            "season": self.season,
            "weather": self.weather,
            "tick": self.tick,
            "time_minutes": self.time_minutes,
            "day_index": self.day_index,
            "calendar_origin_season": self.calendar_origin_season,
            "territory_cooldowns": dict(self.territory_cooldowns),
            "species": {k: asdict(v) for k, v in self.species.items()},
            "individuals": {k: asdict(v) for k, v in self.individuals.items()},
            "resources": {k: asdict(v) for k, v in self.resources.items()},
            "events": [asdict(e) for e in self.events],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    @classmethod
    def _species_from_dict(cls, raw: dict[str, Any]) -> Species:
        payload = dict(raw)
        payload["diet"] = tuple(payload["diet"])
        if "breeding_seasons" in payload:
            payload["breeding_seasons"] = tuple(payload["breeding_seasons"])
        return Species(**payload)

    @classmethod
    def from_json(cls, payload: str) -> "World":
        raw = json.loads(payload)
        species = {k: cls._species_from_dict(v) for k, v in raw["species"].items()}
        individuals = {k: Individual(**v) for k, v in raw["individuals"].items()}
        resources = {k: ResourcePatch(**v) for k, v in raw["resources"].items()}
        return cls(
            raw["seed"],
            raw["ambient_temp_c"],
            raw["season"],
            raw["weather"],
            species,
            individuals,
            resources,
            raw["tick"],
            raw["time_minutes"],
            raw.get("day_index", 0),
            raw.get("calendar_origin_season", raw["season"]),
            [Event(**e) for e in raw.get("events", [])],
            dict(raw.get("territory_cooldowns", {})),
        )


def create_demo_world(seed: int = 17) -> World:
    catalog = json.loads(Path(__file__).with_name("species.json").read_text(encoding="utf-8"))
    species = {k: World._species_from_dict(v) for k, v in catalog.items()}
    individuals = {
        "fox-001": Individual("fox-001", "hanabikari", 900, "F", 2, 2, hunger=67, energy=75, relationships={"fox-002": 0.85}),
        "fox-002": Individual("fox-002", "hanabikari", 870, "M", 3, 2, hunger=62, energy=75, relationships={"fox-001": 0.85}),
        "fox-kit-01": Individual(
            "fox-kit-01", "hanabikari", 40, "F", 2.5, 2.8, hunger=45, energy=90,
            life_stage="juvenile", parent_ids=["fox-001", "fox-002"], guardian_id="fox-001",
        ),
        "deer-001": Individual("deer-001", "tsukitsuno", 1400, "F", 9, 5, hunger=58, energy=80),
        "deer-002": Individual("deer-002", "tsukitsuno", 950, "M", 10, 5, hunger=52, energy=80),
        "rockwing-001": Individual("rockwing-001", "iwabane", 2200, "M", 6, 8, hunger=20, energy=60),
        "riverwing-001": Individual("riverwing-001", "mizuhane", 180, "F", 11, 10, hunger=62, energy=85),
        "riverwing-002": Individual(
            "riverwing-002", "mizuhane", 160, "M", 11.5, 10.5, hunger=60, energy=85,
            relationships={"riverwing-001": 0.75},
        ),
        "emberwing-001": Individual("emberwing-001", "kagaribi", 1800, "F", 16, 5, hunger=78, energy=80),
    }
    resources = {
        "spring-01": ResourcePatch("spring-01", "hot_spring", 4, 4, 100, 2, 37, 2),
        "river-01": ResourcePatch("river-01", "freshwater", 10, 10, 200, 20, 12, 3),
        "meadow-01": ResourcePatch("meadow-01", "grass", 12, 5, 180, 180, 15, 4),
        "orchard-01": ResourcePatch("orchard-01", "fruit", 4, 1, 100, 100, 16, 3),
        "reef-01": ResourcePatch("reef-01", "shellfish", 12, 12, 80, 80, 18, 3),
        "insect-bed-01": ResourcePatch("insect-bed-01", "insects", 8, 7, 120, 120, 17, 3),
        "scavenge-01": ResourcePatch("scavenge-01", "carrion", 17, 7, 30, 30, 15, 2.5),
        "prey-01": ResourcePatch("prey-01", "small_prey", 15, 5.5, 50, 50, 18, 2),
    }
    return World(seed, 7, "winter", "clear", species, individuals, resources)
