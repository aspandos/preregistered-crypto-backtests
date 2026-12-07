import sys

import pytest

from lmap import live_common as LC


@pytest.mark.skipif(sys.platform != "win32", reason="Windows priority classes")
def test_lower_priority_sets_below_normal():
    # Start from Normal so the check means something even when the test run itself was started at BelowNormal.
    k32 = LC._kernel32()
    assert k32.SetPriorityClass(k32.GetCurrentProcess(), 0x20)
    assert LC.priority_class() == 0x20
    LC.lower_priority()
    assert LC.priority_class() == LC.BELOW_NORMAL_PRIORITY_CLASS
