"""Small beam searches for passage focus and coherent, playable note sequences."""
import math
from bisect import bisect_left
from dataclasses import dataclass
from statistics import median


@dataclass(frozen=True)
class Plan:
    score: float = 0
    times: tuple[float, ...] = ()
    focus: str = ""
    block: int = -2


def sequence(nodes, budget, previous, period, beats, continue_phrase=True):
    # Import here to keep mapping's public dispatcher independent of this mode.
    from .mapping import beat_bonus, can_add_note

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
            grid = (beat_bonus(time, beats) - 1) * .35 if beats else 0
            next_beam.append((score + salience + continuity + grid, selected + (time,)))
        # Keep alternative endings/counts so a loud isolated hit cannot erase
        # every path through a quieter complete run. Bound work per passage.
        distinct = {}
        for item in sorted(next_beam, key=lambda item: (-item[0], item[1])):
            key = (len(item[1]), item[1][-2:])
            distinct.setdefault(key, item)
        beam = list(distinct.values())[:24]
    return max(beam, key=lambda item: (item[0], -len(item[1]), item[1]))


def phrase_times(rhythm, melodic, gap, beats):
    from .mapping import credible_beats

    combined = sorted(rhythm + melodic)
    if not combined:
        return []
    beats, period = credible_beats(beats, combined)
    length = min(6., max(2., period * 8)) if beats else 4.
    origin = beats[0] if beats else 0.
    groups = {}
    for focus, source in (("rhythm", rhythm), ("melody", melodic)):
        source_times = [time for time, _ in source]
        for time, strength in source:
            local = [value for _, value in source[bisect_left(source_times, time - 2):bisect_left(source_times, time + 2 + 1e-9)]]
            middle, peak = median(local), max(local)
            if strength < max(middle * .35, peak * .08):
                continue
            salience = .5 + .5 * min(2., strength / middle) ** .5
            block = math.floor((time - origin) / length)
            groups.setdefault(block, {}).setdefault(focus, []).append((time, salience))
    plans = [Plan()]
    for block, sources in sorted(groups.items()):
        next_plans = []
        # Spacing is an average capacity for this planning window, never a
        # hard inter-note gap. Short runs can use the space around them.
        budget = max(1, round(length / gap))
        for plan in plans:
            for focus, nodes in sources.items():
                # Collapse detector duplicates before they can earn rewards.
                unique = []
                for time, salience in sorted(nodes):
                    if unique and time - unique[-1][0] < .035:
                        if salience > unique[-1][1]:
                            unique[-1] = (time, salience)
                    else:
                        unique.append((time, salience))
                # Safety still spans a focus change or a planning boundary.
                same_phrase = plan.focus == focus and plan.block == block - 1
                score, selected = sequence(unique, budget, plan.times[-4:], period, beats, same_phrase)
                if not selected:
                    next_plans.append(Plan(plan.score, plan.times, plan.focus, block))
                    continue
                quality = score / len(selected)
                coverage = min(1., len(selected) / max(1, min(budget, len(unique))))
                # Pitched candidates already pass persistence/energy gates.
                # A small preference lets a clear melodic phrase compete with
                # a perfectly periodic drum pattern without mixing both.
                evidence = quality + .2 * coverage + (.10 if focus == "melody" and len(selected) >= 3 else 0)
                switching = plan.focus and plan.focus != focus and plan.block == block - 1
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
