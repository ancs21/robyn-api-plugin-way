"""Saga orchestrator — run steps forward, compensate in reverse on failure.

A step is (name, do, undo):
    do(results) -> result   # results = list of prior steps' results, in order
    undo(result) -> None    # reverse THIS step's effect

If any do() raises, every already-completed step's undo() runs in reverse order,
then SagaError is raised carrying the failed step and the original exception.
Pure logic, no I/O — import it, don't inject it. The resources steps act on
come from DI (global_dependencies).
"""

from __future__ import annotations


class SagaError(Exception):
    def __init__(self, failed_step, original, compensations_failed):
        self.failed_step = failed_step
        self.original = original
        self.compensations_failed = compensations_failed  # undos that also threw
        super().__init__(f"saga failed at {failed_step!r}: {original!r}")


def run_saga(steps):
    """Run steps in order; on failure compensate completed steps in reverse.

    Returns the list of step results, or raises SagaError.
    """
    done = []      # (undo, result) for completed steps
    results = []   # results so far, passed into each do()
    for name, do, undo in steps:
        try:
            result = do(results)
        except Exception as exc:
            failed = []
            for u, r in reversed(done):
                try:
                    u(r)
                except Exception as ce:  # best-effort undo; collect, keep going
                    failed.append(ce)
            raise SagaError(name, exc, failed) from exc
        done.append((undo, result))
        results.append(result)
    return results


if __name__ == "__main__":
    # self-check: forward order on success, reverse compensation on failure.
    log = []

    def step(name, fail=False):
        def do(_results):
            log.append(f"do:{name}")
            if fail:
                raise RuntimeError(name)
            return name
        return (name, do, lambda r: log.append(f"undo:{r}"))

    assert run_saga([step("a"), step("b")]) == ["a", "b"]

    log.clear()
    try:
        run_saga([step("a"), step("b"), step("c", fail=True)])
        assert False, "should have raised"
    except SagaError as e:
        assert e.failed_step == "c", e.failed_step
    assert log == ["do:a", "do:b", "do:c", "undo:b", "undo:a"], log
    print("saga self-check OK")
