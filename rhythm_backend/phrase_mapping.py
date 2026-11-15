"""Sequence selection and sound-family focus over the Mixed accents baseline."""
import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Plan:
    score: float = 0
    times: tuple[float, ...] = ()
    focus: int = -1
    block: int = -2


def sequence(nodes, budget, previous, period, continue_phrase=True, families=None, focus=-1):
    # Import here to keep mapping's public dispatcher independent of this mode.
    from .mapping import can_add_note

    beam = [(0., ())]
    for time, salience in nodes:
        next_beam = list(beam)  # Skipping remains an explicit alternative.
        for score, selected in beam:
            if len(selected) >= budget or not can_add_note(list(previous[-4:] + selected), time):
                continue
            continuity = 0
            history = (previous[-2:] if continue_phrase else ()) + selected
            if history:
                interval = time - history[-1]
                if interval <= min(1.5, max(.6, period * 2)):
                    continuity += .12
                if len(history) >= 2:
                    earlier = history[-1] - history[-2]
                    if earlier > 0:
                        # Equal, doubled and halved gaps represent related
                        # rhythms. There is no snapping or invented grid note.
                        mismatch = min(abs(math.log2(interval / earlier) - ratio) for ratio in (-1, 0, 1))
                        continuity += .45 * max(0, 1 - mismatch / .22)
            # Salience already includes Mixed accents' beat bonus. A small,
            # stable family preference can break ties without excluding other
            # sounds or replacing a clearly stronger full-mix accent.
            family_bonus = .2 if focus >= 0 and (families or {}).get(time) == focus else 0
            next_beam.append((score + salience + continuity + family_bonus, selected + (time,)))
        # Keep alternative endings/counts so a loud isolated hit cannot erase
        # every path through a quieter complete run. Bound work per passage.
        distinct = {}
        for item in sorted(next_beam, key=lambda item: (-item[0], item[1])):
            key = (len(item[1]), item[1][-2:])
            distinct.setdefault(key, item)
        beam = list(distinct.values())[:24]
    return max(beam, key=lambda item: (item[0], -len(item[1]), item[1]))


def phrase_times(candidates, gap, beats, features=None):
    from .mapping import mixed_passages
    from .song_lanes import sound_families

    if not candidates:
        return []
    # Same candidates, deduplication, local ranking, credible beat bonus and
    # per-passage density allocation as Mixed accents. Only selection changes.
    groups, quotas, _, period = mixed_passages(candidates, gap, beats)
    lookup, centers = sound_families(features or [])
    families = {time: int(np.argmax(np.array(signature) @ centers.T)) for time, signature in lookup.items()} if len(centers) else {}
    plans = [Plan()]
    for block, nodes in sorted(groups.items()):
        if not quotas[block]:
            continue
        next_plans = []
        focuses = sorted({families[time] for time, _ in nodes if time in families}) or [-1]
        for plan in plans:
            for focus in focuses:
                # Safety still spans a focus change or a planning boundary.
                same_phrase = plan.focus == focus and plan.block == block - 1
                score, selected = sequence(nodes, quotas[block], plan.times[-4:], period, same_phrase, families, focus)
                if not selected:
                    next_plans.append(Plan(plan.score, plan.times, plan.focus, block))
                    continue
                quality = score / len(selected)
                coverage = min(1., len(selected) / quotas[block])
                evidence = quality + .2 * coverage
                switching = plan.focus >= 0 and plan.focus != focus and plan.block == block - 1
                cost = .22 if switching else 0
                # A long rest provides a natural opportunity to change focus.
                if plan.times and selected[0] - plan.times[-1] > max(.8, period * 2):
                    cost *= .25
                next_plans.append(Plan(plan.score + evidence - cost, plan.times + selected, focus, block))
        # Preserve a path for each focus plus alternative recent histories.
        distinct = {}
        for plan in sorted(next_plans, key=lambda item: (-item.score, item.focus, item.times)):
            distinct.setdefault((plan.focus, plan.times[-4:]), plan)
        ranked = list(distinct.values())
        best_focus = {}
        for plan in ranked:
            best_focus.setdefault(plan.focus, plan)
        retained = list(best_focus.values())
        plans = (retained + [plan for plan in ranked if plan not in retained])[:6] or plans
    return list(max(plans, key=lambda plan: (plan.score, plan.times)).times)
