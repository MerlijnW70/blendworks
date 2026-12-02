"""Stages of a composed place and their dependency order: each stage names the stages it needs, and runs after them."""

from dataclasses import dataclass

from ...core.errors import FAILED, BridgeError


@dataclass(frozen=True)
class Stage:
    name: str
    needs: tuple
    run: object
    reason: str


def ordered(stages):
    known = {stage.name: stage for stage in stages}
    done, order, path = set(), [], []

    def visit(stage):
        if stage.name in done:
            return
        if stage.name in path:
            raise BridgeError(FAILED, f"the place stages depend on each other in a cycle: {' -> '.join(path + [stage.name])}")
        path.append(stage.name)
        for need in stage.needs:
            if need not in known:
                raise BridgeError(FAILED, f"stage {stage.name} needs {need}, which no stage provides")
            visit(known[need])
        path.pop()
        done.add(stage.name)
        order.append(stage)

    for stage in stages:
        visit(stage)
    return order


def run(stages, site):
    report = {}
    for stage in ordered(stages):
        result = stage.run(site)
        if result is not None:
            report[stage.name] = result
    return report


def describe(stages):
    return [{"stage": stage.name, "needs": list(stage.needs), "reason": stage.reason} for stage in ordered(stages)]
