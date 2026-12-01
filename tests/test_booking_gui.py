"""Exercise real Tk callbacks against the API without a running HTTP server."""
import time
import tkinter as tk

import pytest
from fastapi.testclient import TestClient

from app import SalonApp
from salon_pos.demo import create_demo_app


class LocalApi:
    def __init__(self, client, headers=None):
        self.client = client
        self.headers = headers or {}

    def request(self, method, path, **kwargs):
        result = self.client.request(method, path, headers={**self.headers, **kwargs.pop("headers", {})}, **kwargs)
        if result.is_error:
            raise ValueError(str(result.json()["detail"]))
        return result.json()


def settle(app, page):
    deadline = time.monotonic() + 5
    def busy():
        def pending(widget):
            return getattr(widget,"busy",False) is True or any(pending(w) for w in widget.winfo_children())
        return pending(app)
    app.update()
    while busy() and time.monotonic() < deadline:
        app.update()
        time.sleep(0.01)
    app.update()
    assert not busy(), "GUI request did not finish"


def test_legacy_customer_booking_form(monkeypatch, tk_gc):
    monkeypatch.delenv("MANAGER_API_KEY", raising=False)
    api = LocalApi(TestClient(create_demo_app()))
    try:
        customer = SalonApp(customer=True, api=api)
    except tk.TclError as exc:
        pytest.skip(f"Tk/display unavailable: {exc}")
    try:
        customer.withdraw()
        form = customer.pages["Booking"]
        settle(customer, form)
        assert len(form.services) == 2
        form.name.insert(0, "Nia")
        form.phone.insert(0, "081234567890")
        form.time.insert(0, "invalid")
        form.submit()
        assert "valid" in form.message.cget("text")
        form.time.delete(0, "end")
        form.time.insert(0, "10:00")
        form.submit_button.invoke()
        settle(customer, form)
        assert "Booking #1 diterima" in form.message.cget("text")
        assert form.name.get() == "Nia" and form.time.get() == ""
    finally:
        customer.destroy()
