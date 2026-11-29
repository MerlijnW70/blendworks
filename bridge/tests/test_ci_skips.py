import contextlib
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import CI_VARIABLE, ci_skip_reason, run, skip_on_ci

REASON = "needs hardware the runner lacks"


@skip_on_ci(REASON)
def marked_case(bridge):
    raise AssertionError("must not run on CI")


def plain_case(bridge):
    bridge.ok("new_scene")


def inner(environment):
    namespace = {"test_inner_marked": marked_case, "test_inner_plain": plain_case}
    previous = os.environ.get(CI_VARIABLE)
    if environment is None:
        os.environ.pop(CI_VARIABLE, None)
    else:
        os.environ[CI_VARIABLE] = environment
    output = io.StringIO()
    try:
        with contextlib.redirect_stdout(output):
            run(namespace)
        return True, output.getvalue()
    except AssertionError:
        return False, output.getvalue()
    finally:
        if previous is None:
            os.environ.pop(CI_VARIABLE, None)
        else:
            os.environ[CI_VARIABLE] = previous


def test_a_marker_gives_its_reason_only_on_ci(bridge):
    assert ci_skip_reason(marked_case, {CI_VARIABLE: "1"}) == REASON
    assert ci_skip_reason(marked_case, {}) is None
    assert ci_skip_reason(marked_case, {CI_VARIABLE: "0"}) is None
    assert ci_skip_reason(plain_case, {CI_VARIABLE: "1"}) is None


def test_a_run_on_ci_skips_the_marked_test_and_says_why(bridge):
    passed, output = inner("1")
    assert passed, output
    assert f"skip test_inner_marked: {REASON}" in output
    assert "ok   test_inner_plain" in output
    assert "1 of 1 passed, 1 skipped on CI" in output


def test_a_run_elsewhere_still_runs_the_marked_test(bridge):
    passed, output = inner(None)
    assert not passed
    assert "FAIL test_inner_marked" in output


run(globals())
