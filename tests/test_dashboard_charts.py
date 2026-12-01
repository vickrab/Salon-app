import tkinter as tk

from app import SalonApp
from live_views import Chart
from test_booking_gui import LocalApi, settle
from test_live import live_client, owner_headers
from views import DataTable, rupiah
from ui_theme import ACCENT, INK, MUTED, BACKGROUND


def test_dashboard_uses_data_appropriate_charts_and_fills_missing_days(live_client,tk_gc):
    app = SalonApp(api=LocalApi(live_client,owner_headers(live_client)))
    errors = []
    app.report_callback_exception = lambda *args:errors.append(str(args[1]))
    try:
        settle(app,app.visible_page)
        app.show_page("Dashboard")
        page = app.pages["Dashboard"]
        settle(app,page)
        page.render({"pendapatan":300000,"transaksi":2,"unhandled":0,
            "harian":[{"tanggal":"2026-11-01","total":100000},{"tanggal":"2026-11-03","total":200000}],
            "layanan":[{"nama":f"Layanan {i}","jumlah":i+1} for i in range(6)],
            "karyawan":[{"nama":"Sari","total":300000,"rating":5},{"nama":"Dewi","total":0,"rating":None}]})
        app.update()
        charts = [w for panel in page.grid_panel.winfo_children() for w in panel.winfo_children() if isinstance(w,Chart)]
        assert [c.kind for c in charts] == ["metric","metric","line","donut","bar","rating"]
        assert charts[2].rows[1] == ("2026-11-02",0)
        assert len(charts[2].canvas.find_withtag("trend-line")) == 1
        assert len(charts[2].canvas.find_withtag("trend-point")) == 3
        assert len(charts[3].canvas.find_withtag("donut-slice")) == 5
        assert len(charts[4].canvas.find_withtag("bar")) == 2
        assert len(charts[5].canvas.find_withtag("rating-point")) == 1
        assert any(charts[5].canvas.itemcget(i,"text") == "Belum ada rating"
                   for i in charts[5].canvas.find_all() if charts[5].canvas.type(i) == "text")
        app.geometry("1000x700")
        app.update()
        assert page.charts.canvas.yview()[1] < 1
        page.enlarge(page.tiles[3])
        app.update()
        detail = next(w for w in page.winfo_children() if isinstance(w,tk.Toplevel))
        table = next(w for w in detail.winfo_children() if isinstance(w,DataTable))
        assert len(table.tree.get_children()) == 6
        assert {table.tree.item(i,"values")[0] for i in table.tree.get_children()} == {
            f"Layanan {i}" for i in range(6)}
        detail.destroy()
        charts[2].rows = [("2026-11-01",0)]
        charts[2].draw()
        assert len(charts[2].canvas.find_withtag("trend-point")) == 1
        charts[3].rows = [("Belum ada",0)]
        charts[3].draw()
        assert not charts[3].canvas.find_withtag("donut-slice")
        assert not errors,errors
    finally:
        app.destroy()


def test_readable_palette_and_indonesian_money():
    def luminance(color):
        channels = [int(color[i:i+2],16)/255 for i in (1,3,5)]
        channels = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in channels]
        return sum(v*w for v,w in zip(channels,(.2126,.7152,.0722)))
    for fg,bg in ((INK,BACKGROUND),(MUTED,"#FFFFFF"),("#FFFFFF",ACCENT)):
        light,dark = sorted((luminance(fg),luminance(bg)),reverse=True)
        assert (light+.05)/(dark+.05) >= 4.5
    assert rupiah("1234.50") == "Rp 1.234,50"
