"""Island-model evolutionary search for the unified V2 policy genome.

The islands are a search topology, not four competing submission agents.  All
islands use the same genome schema and periodically exchange complete genomes.
Keeping the island id in every population row makes the source of a candidate
auditable without allowing one island to silently mutate another island's
genes.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, fields
import random
from typing import Any, Callable, Iterable

from .unified_genome_v2 import (
    PRODUCTS,
    UnifiedPolicyGenomeV2,
    mutate_unified_genome_v2,
    migrate_v1_genome_to_v2,
    random_unified_genome_v2,
    repair_unified_genome_v2,
    unified_genome_v2_from_dict,
)


ISLAND_NAMES = (
    "transfer",
    "livestock",
    "crop_market",
    "exploration",
)


@dataclass(frozen=True)
class VariationPolicy:
    """Immutable per-cycle allocation for candidate-generation mechanisms."""

    local_mutation: int = 40
    recombination: int = 25
    random_exploration: int = 20
    boundary_stress: int = 10
    transfer_guided: int = 5

    def validate(self) -> None:
        values = asdict(self)
        if any(not isinstance(value, int) or value < 0 for value in values.values()):
            raise ValueError("variation weights must be non-negative integers")
        if sum(values.values()) != 100:
            raise ValueError("variation weights must sum to 100")

    def quotas(self, size: int) -> dict[str, int]:
        if size < 1:
            raise ValueError("variation population size must be positive")
        self.validate()
        values = asdict(self)
        result = {name: size * weight // 100 for name, weight in values.items()}
        remainder = size - sum(result.values())
        ranked = sorted(values, key=lambda name: (size * values[name] % 100, values[name]), reverse=True)
        for name in ranked[:remainder]:
            result[name] += 1
        return result


BALANCED_VARIATION_POLICY = VariationPolicy()


def variation_policy_by_name(name: str) -> VariationPolicy:
    policies = {
        "explore_v1": VariationPolicy(25, 20, 30, 20, 5),
        "balanced_v1": BALANCED_VARIATION_POLICY,
        "fine_v1": VariationPolicy(55, 25, 10, 5, 5),
        "verify_v1": VariationPolicy(65, 20, 5, 5, 5),
    }
    try:
        return policies[name]
    except KeyError as error:
        raise ValueError("unknown variation policy: " + name) from error


def variation_arm(source_arm: str) -> str:
    """Recover the immutable variation mechanism from a population row."""
    for arm in asdict(BALANCED_VARIATION_POLICY):
        if str(source_arm).endswith(arm):
            return arm
    raise ValueError("population row has no recognized variation arm: " + str(source_arm))


def select_variation_quota_rows(
    rows: Iterable[dict[str, Any]], *, size: int,
    score: Callable[[dict[str, Any]], float], policy: VariationPolicy,
) -> list[dict[str, Any]]:
    """Keep R2 surrogate filtering from collapsing all candidates to one arm."""
    quotas = policy.quotas(size)
    grouped: dict[str, list[dict[str, Any]]] = {arm: [] for arm in quotas}
    for row in rows:
        grouped[variation_arm(str(row.get("source_arm", "")))].append(row)
    selected: list[dict[str, Any]] = []
    for arm, quota in quotas.items():
        ranked = sorted(grouped[arm], key=score, reverse=True)
        if len(ranked) < quota:
            raise ValueError(f"variation arm {arm} has {len(ranked)} candidates but needs {quota}")
        selected.extend(ranked[:quota])
    return selected


def annealed_variation_policy(iteration: int, *, period: int = 20) -> VariationPolicy:
    """Use coarse-to-fine search while retaining an escape route at every stage."""
    if period != 20:
        raise ValueError("the current annealing schedule is defined for a 20-cycle period")
    position = iteration % period
    if position < 5:
        return VariationPolicy(25, 20, 30, 20, 5)
    if position < 12:
        return VariationPolicy(40, 30, 15, 10, 5)
    if position < 18:
        return VariationPolicy(55, 25, 10, 5, 5)
    return VariationPolicy(65, 20, 5, 5, 5)

# This is deliberately separate from the general mutation operator.  A
# phase-only experiment must preserve every macro and execution field so its
# result identifies the causal effect of the phase controller alone.
PHASE_CONTROL_FIELDS = (
    "cash_to_hire_threshold", "cash_to_land_threshold",
    "livestock_expansion_condition", "market_hold_condition",
    "town_demand_switch_threshold", "endgame_horizon",
    "workload_per_hand_limit",
)

# Execution fields are deliberately excluded from macro experiments.  The
# compiler reads them directly, so allowing them to drift would make a claimed
# "macro" improvement impossible to attribute.
EXECUTION_CONTROL_FIELDS = (
    "executor_profile",
    "transport_priority_from_day",
    "productive_hours_per_unit",
    "persistent_task_bonus",
)
MACRO_CONTROL_FIELDS = tuple(
    item.name for item in fields(UnifiedPolicyGenomeV2)
    if item.name not in PHASE_CONTROL_FIELDS + EXECUTION_CONTROL_FIELDS
)


def _quota(size: int) -> dict[str, int]:
    if size < len(ISLAND_NAMES):
        raise ValueError("population size must be at least four")
    base, remainder = divmod(size, len(ISLAND_NAMES))
    return {
        name: base + (index < remainder)
        for index, name in enumerate(ISLAND_NAMES)
    }


def _with_executor(
    genome: UnifiedPolicyGenomeV2, fixed_executor: str,
) -> UnifiedPolicyGenomeV2:
    values = asdict(genome)
    values["executor_profile"] = fixed_executor
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))


def _set_values(
    genome: UnifiedPolicyGenomeV2,
    fixed_executor: str,
    **updates: Any,
) -> UnifiedPolicyGenomeV2:
    values = asdict(genome)
    values.update(updates)
    values["executor_profile"] = fixed_executor
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))


def _livestock_seed(rng: random.Random, fixed_executor: str) -> UnifiedPolicyGenomeV2:
    genome = random_unified_genome_v2(rng)
    return _set_values(
        genome,
        fixed_executor,
        wheat_plots=rng.randint(10, 28),
        strawberry_plots=rng.randint(4, 18),
        target_geese=rng.randint(0, 2),
        target_cows=rng.randint(4, 10),
        target_sheep=rng.randint(2, 6),
        animal_purchase_start_day=rng.randint(2, 8),
        animal_purchase_last_day=rng.randint(11, 18),
        animal_max_daily_purchase=rng.randint(1, 3),
        feed_reserve_days=rng.randint(2, 5),
        operating_cash_reserve=rng.randrange(1_000, 3_001, 250),
    )


def _crop_market_seed(rng: random.Random, fixed_executor: str) -> UnifiedPolicyGenomeV2:
    genome = random_unified_genome_v2(rng)
    return _set_values(
        genome,
        fixed_executor,
        wheat_plots=rng.randint(8, 24),
        tomato_plots=rng.randint(2, 12),
        strawberry_plots=rng.randint(8, 22),
        melon_plots=rng.randint(2, 12),
        crop_stop_day=rng.randint(18, 25),
        liquidate_day=rng.randint(24, 29),
        strawberry_minimum_price_ratio=round(rng.uniform(0.75, 1.30), 2),
        melon_minimum_price_ratio=round(rng.uniform(0.70, 1.25), 2),
        shed_pressure_limit=rng.randint(60, 120),
    )


def _negative_or_random(rng: random.Random, fixed_executor: str) -> UnifiedPolicyGenomeV2:
    return _with_executor(random_unified_genome_v2(rng), fixed_executor)


def _source_genomes(source_rows: Iterable[dict[str, Any]]) -> list[UnifiedPolicyGenomeV2]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in source_rows:
        if "genome" in row:
            grouped[str(row.get("genome_id", len(grouped)))].append(row)

    def score(rows: list[dict[str, Any]]) -> float:
        values = []
        for row in rows:
            value = row.get("final_score", row.get("score_difference", row.get("score", 0.0)))
            values.append(float(value))
        return sum(values) / len(values) if values else float("-inf")

    ranked = sorted(grouped.values(), key=score, reverse=True)
    genomes: list[UnifiedPolicyGenomeV2] = []
    for rows in ranked:
        try:
            values = rows[0]["genome"]
            try:
                genomes.append(unified_genome_v2_from_dict(values))
            except ValueError:
                # Historical V1 labels are still valid transfer sources; map
                # them explicitly instead of silently dropping the source arm.
                genomes.append(migrate_v1_genome_to_v2(values))
        except (KeyError, TypeError, ValueError):
            continue
    return genomes


class IslandPopulationManager:
    """Create and evolve one population partitioned into four islands."""

    def __init__(self, *, fixed_executor: str = "E2_transport_chain") -> None:
        self.fixed_executor = fixed_executor

    def initial_population(
        self,
        size: int,
        *,
        seed: int,
        source_rows: Iterable[dict[str, Any]] = (),
        proposal_genomes: Iterable[UnifiedPolicyGenomeV2] = (),
    ) -> list[dict[str, Any]]:
        quotas = _quota(size)
        rng = random.Random(seed)
        sources = [
            _with_executor(genome, self.fixed_executor)
            for genome in _source_genomes(source_rows)
        ]
        rows: list[dict[str, Any]] = []
        seen: set[UnifiedPolicyGenomeV2] = set()

        def add(genome: UnifiedPolicyGenomeV2, island: str, source_arm: str) -> None:
            genome = _with_executor(genome, self.fixed_executor)
            if genome in seen:
                return
            seen.add(genome)
            rows.append({
                "genome_id": len(rows),
                "island_id": island,
                "source_arm": source_arm,
                "generation": 0,
                "genome": asdict(genome),
            })

        for proposal in proposal_genomes:
            if sum(row["island_id"] == "transfer" for row in rows) >= quotas["transfer"]:
                break
            add(proposal, "transfer", "llm_validated_genome_patch")

        for island in ISLAND_NAMES:
            target = quotas[island]
            if island == "transfer" and sources:
                for index in range(target):
                    base = sources[index % len(sources)]
                    candidate = base if index < min(target, len(sources)) else mutate_unified_genome_v2(base, rng, 0.16)
                    add(candidate, island, "island_transfer")
            while sum(row["island_id"] == island for row in rows) < target:
                if island == "livestock":
                    candidate = _livestock_seed(rng, self.fixed_executor)
                    arm = "island_livestock"
                elif island == "crop_market":
                    candidate = _crop_market_seed(rng, self.fixed_executor)
                    arm = "island_crop_market"
                elif island == "transfer" and sources:
                    candidate = mutate_unified_genome_v2(rng.choice(sources), rng, 0.28)
                    arm = "island_transfer_mutation"
                else:
                    candidate = _negative_or_random(rng, self.fixed_executor)
                    arm = "island_random_exploration"
                add(candidate, island, arm)
                if len(rows) > size * 3:
                    raise RuntimeError("could not build a unique island population")
        return rows

    def phase_control_population(
        self,
        incumbent: UnifiedPolicyGenomeV2,
        *,
        size: int,
        seed: int,
        parent_genomes: Iterable[UnifiedPolicyGenomeV2] = (),
        variation_policy: VariationPolicy = BALANCED_VARIATION_POLICY,
    ) -> list[dict[str, Any]]:
        """Expand only phase-controller genes around one audited incumbent."""
        if size < len(ISLAND_NAMES):
            raise ValueError("population size must be at least four")
        base = _with_executor(incumbent, self.fixed_executor)
        parents = [base, *(_with_executor(parent, self.fixed_executor) for parent in parent_genomes)]
        rng = random.Random(seed)
        arm_quotas = variation_policy.quotas(size)
        rows: list[dict[str, Any]] = []
        seen: set[UnifiedPolicyGenomeV2] = set()

        def add(genome: UnifiedPolicyGenomeV2, island: str, arm: str) -> bool:
            genome = _with_executor(genome, self.fixed_executor)
            if genome in seen:
                return False
            seen.add(genome)
            rows.append({
                "genome_id": len(rows), "island_id": island,
                "source_arm": arm, "generation": 0, "genome": asdict(genome),
            })
            return True

        phase_choices = {
            "cash_to_hire_threshold": (0, *range(500, 3001, 250)),
            "cash_to_land_threshold": (0, *range(1000, 4001, 250)),
            "livestock_expansion_condition": (0, *range(500, 3501, 250)),
            "market_hold_condition": (0.0, *[round(0.65 + 0.05 * i, 2) for i in range(14)]),
            "town_demand_switch_threshold": (0, *range(7, 25)),
            "endgame_horizon": (0, *range(2, 9)),
            "workload_per_hand_limit": (0, *range(8, 37)),
        }

        def random_phase(parent: UnifiedPolicyGenomeV2, *, count: int | None = None) -> UnifiedPolicyGenomeV2:
            values = asdict(parent)
            names = list(phase_choices)
            if count is None:
                selected = names
            else:
                selected = rng.sample(names, min(count, len(names)))
            for name in selected:
                # A phase operator must be a real perturbation.  Selecting
                # the incumbent value here made a one-parent population far
                # smaller than its declared candidate budget.
                options = [value for value in phase_choices[name] if value != values[name]]
                values[name] = rng.choice(options or phase_choices[name])
            return _with_executor(repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values)), self.fixed_executor)

        def candidate(arm: str) -> UnifiedPolicyGenomeV2:
            parent = rng.choice(parents)
            if arm == "local_mutation":
                # A seven-field controller has too few one-field neighbours
                # to supply a 40% quota of a 1,000-candidate R1.  Two or
                # three small changes remain local while making the declared
                # budget feasible and auditable.
                return random_phase(parent, count=rng.choice((2, 2, 3)))
            if arm == "recombination":
                # In an R1 phase experiment there is often just one audited
                # incumbent.  Create two independent phase variants first;
                # recombining the incumbent with itself cannot explore.
                left = random_phase(parent, count=2)
                right_parent = rng.choice(parents) if len(parents) > 1 else parent
                right = random_phase(right_parent, count=2)
                values = asdict(left); other_values = asdict(right)
                for name in PHASE_CONTROL_FIELDS:
                    values[name] = rng.choice((values[name], other_values[name]))
                return _with_executor(repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values)), self.fixed_executor)
            if arm == "boundary_stress":
                return random_phase(parent, count=rng.choice((5, 6, 7)))
            if arm == "transfer_guided":
                return random_phase(parent, count=1)
            return random_phase(parent)

        arm_counts: dict[str, int] = {name: 0 for name in arm_quotas}
        if add(base, "transfer", "phase_control_transfer_guided"):
            arm_counts["transfer_guided"] = 1
        index = 0
        for arm, target in arm_quotas.items():
            while arm_counts[arm] < target:
                if add(candidate(arm), ISLAND_NAMES[index % len(ISLAND_NAMES)], f"phase_control_{arm}"):
                    arm_counts[arm] += 1
                index += 1
                if index > size * 40:
                    raise RuntimeError("could not build a unique phase-control population")
        return rows

    def macro_control_population(
        self,
        incumbent: UnifiedPolicyGenomeV2,
        *,
        size: int,
        seed: int,
        parent_genomes: Iterable[UnifiedPolicyGenomeV2] = (),
        variation_policy: VariationPolicy = BALANCED_VARIATION_POLICY,
    ) -> list[dict[str, Any]]:
        """Expand only macro genes, preserving phase and execution controls.

        We sample values from the declared V2 macro domain, then copy them
        into one audited incumbent.  This is intentionally stricter than the
        general island initializer: all non-macro fields are byte-for-byte
        equal after genome repair.
        """
        if size < len(ISLAND_NAMES):
            raise ValueError("population size must be at least four")
        base = _with_executor(incumbent, self.fixed_executor)
        parents = [base, *(_with_executor(parent, self.fixed_executor) for parent in parent_genomes)]
        rng = random.Random(seed)
        arm_quotas = variation_policy.quotas(size)
        rows: list[dict[str, Any]] = []
        seen: set[UnifiedPolicyGenomeV2] = set()

        def add(genome: UnifiedPolicyGenomeV2, island: str, arm: str) -> bool:
            genome = _with_executor(genome, self.fixed_executor)
            if genome in seen:
                return False
            seen.add(genome)
            rows.append({
                "genome_id": len(rows), "island_id": island,
                "source_arm": arm, "generation": 0, "genome": asdict(genome),
            })
            return True

        def macro_from_random(parent: UnifiedPolicyGenomeV2, probability: float) -> UnifiedPolicyGenomeV2:
            values = asdict(parent)
            sampled = asdict(random_unified_genome_v2(rng))
            # Blend local and global moves.  The fixed-layer copy below is
            # what gives the experiment its causal isolation guarantee.
            for field_name in MACRO_CONTROL_FIELDS:
                if rng.random() < probability:
                    values[field_name] = sampled[field_name]
            if all(values[name] == getattr(parent, name) for name in MACRO_CONTROL_FIELDS):
                field_name = rng.choice(MACRO_CONTROL_FIELDS)
                # Re-draw until this operator produces a true mutation.
                while sampled[field_name] == getattr(parent, field_name):
                    sampled = asdict(random_unified_genome_v2(rng))
                values[field_name] = sampled[field_name]
            for field_name in PHASE_CONTROL_FIELDS + EXECUTION_CONTROL_FIELDS:
                values[field_name] = getattr(base, field_name)
            return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))

        def candidate(arm: str) -> UnifiedPolicyGenomeV2:
            parent = rng.choice(parents)
            if arm == "local_mutation":
                return macro_from_random(parent, 0.12)
            if arm == "recombination":
                other = rng.choice(parents); values = asdict(parent); other_values = asdict(other)
                for name in MACRO_CONTROL_FIELDS:
                    values[name] = rng.choice((values[name], other_values[name]))
                if all(values[name] == getattr(parent, name) for name in MACRO_CONTROL_FIELDS):
                    return macro_from_random(parent, 0.20)
                for name in PHASE_CONTROL_FIELDS + EXECUTION_CONTROL_FIELDS:
                    values[name] = getattr(base, name)
                return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))
            if arm == "boundary_stress":
                return macro_from_random(parent, 0.85)
            if arm == "transfer_guided":
                return macro_from_random(parent, 0.30)
            return macro_from_random(parent, 0.65)

        arm_counts: dict[str, int] = {name: 0 for name in arm_quotas}
        if add(base, "transfer", "macro_control_transfer_guided"):
            arm_counts["transfer_guided"] = 1
        index = 0
        for arm, target in arm_quotas.items():
            while arm_counts[arm] < target:
                if add(candidate(arm), ISLAND_NAMES[index % len(ISLAND_NAMES)], f"macro_control_{arm}"):
                    arm_counts[arm] += 1
                index += 1
                if index > size * 60:
                    raise RuntimeError("could not build a unique macro-control population")
        return rows

    def next_population(
        self,
        labels: Iterable[dict[str, Any]],
        *,
        size: int,
        seed: int,
        generation: int,
        surrogate: dict[str, Any] | None = None,
        migration_count: int = 1,
    ) -> list[dict[str, Any]]:
        """Make one island-local generation and migrate complete genomes.

        ``surrogate`` is optional so the first empirical generation can retain
        diversity.  When supplied, it ranks each island's empirical elites by
        the model but still reserves random and migration slots.
        """
        from .unified_surrogate_v2 import predict

        rng = random.Random(seed)
        grouped: dict[str, dict[int, list[dict[str, Any]]]] = {
            island: defaultdict(list) for island in ISLAND_NAMES
        }
        for row in labels:
            island = str(row.get("island_id", ""))
            if island not in grouped:
                island = self._infer_island(row)
            try:
                grouped[island][int(row["genome_id"])].append(row)
            except (KeyError, TypeError, ValueError):
                continue

        def empirical_score(rows: list[dict[str, Any]]) -> float:
            values = [
                float(row.get("final_score", row.get("score_difference", row.get("score", 0.0))))
                for row in rows
            ]
            return sum(values) / len(values) if values else float("-inf")

        def ranked_genomes(island: str) -> list[UnifiedPolicyGenomeV2]:
            candidates: list[tuple[float, UnifiedPolicyGenomeV2]] = []
            for rows in grouped[island].values():
                try:
                    genome = unified_genome_v2_from_dict(rows[0]["genome"])
                except (KeyError, TypeError, ValueError):
                    continue
                score = empirical_score(rows)
                if surrogate:
                    score = float(surrogate_score(surrogate, genome, score, predict))
                candidates.append((score, genome))
            candidates.sort(key=lambda pair: pair[0], reverse=True)
            return [genome for _, genome in candidates]

        quotas = _quota(size)
        elites = {island: ranked_genomes(island) for island in ISLAND_NAMES}
        global_elites = [genome for island in ISLAND_NAMES for genome in elites[island][:2]]
        rows: list[dict[str, Any]] = []
        # A genome may legitimately exist on two islands after migration;
        # uniqueness is enforced within each island, not globally.
        seen: set[tuple[str, UnifiedPolicyGenomeV2]] = set()

        def add(genome: UnifiedPolicyGenomeV2, island: str, arm: str) -> None:
            genome = _with_executor(genome, self.fixed_executor)
            key = (island, genome)
            if key in seen or len(rows) >= size:
                return
            seen.add(key)
            rows.append({
                "genome_id": len(rows),
                "island_id": island,
                "source_arm": arm,
                "generation": generation,
                "genome": asdict(genome),
            })

        # Preserve local elites, then perform island-local variation.
        for island in ISLAND_NAMES:
            local = elites[island]
            # Reserve slots before local variation so migration is a real
            # population operation rather than a label attached to a
            # duplicate genome that gets removed by the uniqueness guard.
            target = max(1, quotas[island] - migration_count)
            for genome in local[:max(1, min(3, target))]:
                add(genome, island, "island_elite")
            while sum(row["island_id"] == island for row in rows) < target:
                parent = rng.choice(local) if local else _negative_or_random(rng, self.fixed_executor)
                arm = rng.choices(
                    ("local_mutation", "local_random", "boundary_stress"),
                    weights=(65, 25, 10),
                )[0]
                if arm == "local_mutation":
                    candidate = mutate_unified_genome_v2(parent, rng, rng.choice((0.06, 0.12, 0.20)))
                elif arm == "boundary_stress":
                    candidate = mutate_unified_genome_v2(parent, rng, 0.35)
                else:
                    candidate = random_unified_genome_v2(rng)
                add(candidate, island, f"island_{arm}")

        # Ring migration exchanges complete genomes, never individual fields.
        if global_elites and migration_count > 0:
            for index, island in enumerate(ISLAND_NAMES):
                source = global_elites[(index + 1) % len(global_elites)]
                add(source, island, "island_migration_complete_genome")
        while len(rows) < size:
            add(random_unified_genome_v2(rng), ISLAND_NAMES[len(rows) % len(ISLAND_NAMES)], "island_fill_random")
        return rows

    @staticmethod
    def _infer_island(row: dict[str, Any]) -> str:
        arm = str(row.get("source_arm", ""))
        if "livestock" in arm:
            return "livestock"
        if "market" in arm or "crop" in arm:
            return "crop_market"
        if "transfer" in arm or "elite" in arm:
            return "transfer"
        return "exploration"


def surrogate_score(
    model: dict[str, Any],
    genome: UnifiedPolicyGenomeV2,
    empirical: float,
    predict_fn,
) -> float:
    """Return a guarded surrogate score, falling back to empirical evidence."""
    try:
        values = asdict(genome)
        margin = predict_fn(model["regression"], values)
        win = predict_fn(model["classifier"], values)
        rank = predict_fn(model["ranker"], values)
        return float(margin) + 10_000.0 * (float(win) - 0.5) + 100.0 * float(rank)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return empirical
