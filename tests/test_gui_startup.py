"""A visible mainloop must keep processing timers, navigation, and resize events."""
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize("role", ["owner", "employee", "customer"])
def test_visible_window_stays_responsive(role):
    script = r'''
import sys
import time
import tkinter as tk
from app import SalonApp

class Api:
    def request(self, method, path, **kwargs):
        if path == "/catalog":
            return {"source":{"mode":"demo","database":"uji"},"layanan":[]}
        if path == "/employee/me":
            return {"karyawan": {"nama": "Uji"}, "pekerjaan": [], "total_nilai": 0,
                    "total_komisi": 0, "komisi_transaksi_lunas": 0}
        return []

start = time.perf_counter()
role = sys.argv[1]
try:
    app = SalonApp(customer=role == "customer", employee=role == "employee", api=Api())
except tk.TclError:
    raise SystemExit(77)
errors = []
app.report_callback_exception = lambda *args: errors.append(str(args[1]))
ready = time.perf_counter() - start
ticks = []

def tick():
    ticks.append(time.perf_counter())
    assert app.winfo_ismapped()
    if len(ticks) == 1:
        page = "Management" if role == "owner" else "Status kunjungan" if role == "customer" else "Feedback"
        app.show_page(page)
    elif len(ticks) == 2:
        app.geometry("1150x780")
    elif len(ticks) == 3:
        app.destroy()
        return
    app.after(100, tick)

app.after(100, tick)
app.mainloop()
assert len(ticks) == 3 and not errors, errors
print(f"{role}: ready={ready:.3f}s; navigation/resize/timers OK")
'''
    result = subprocess.run(
        [sys.executable, "-c", script, role],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True, text=True, timeout=10,
    )
    if result.returncode == 77:
        pytest.skip("Tk/display unavailable")
    assert result.returncode == 0, result.stdout + result.stderr
