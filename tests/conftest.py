import gc

import pytest


@pytest.fixture
def tk_gc():
    # Tests create multiple Tk interpreters; finalize them on the GUI thread, not HTTP workers.
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        gc.collect()
        if was_enabled:
            gc.enable()
