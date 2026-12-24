import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from mmm_python import *
from testing_mmm_audio import ctrl_c_tests, messenger_tests, osc_tests

def test_control_spec():
    spec = ControlSpec(20.0, 20000.0, 5)
    assert spec.unnormalize(0.5) < 1000
    assert spec.normalize(10000) > 0.75

def run_tests(tests):
    """Run every function whose name starts with "test_".

    Args:
        tests: A dict of names and values, such as `vars(module)`.
    """
    for name, test in list(tests.items()):
        if name.startswith("test_") and callable(test):
            test()
            print("PASS", name)

if __name__ == "__main__":
    run_tests(globals())
    for module in [messenger_tests, osc_tests, ctrl_c_tests]:
        run_tests(vars(module))
