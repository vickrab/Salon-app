from decimal import Decimal

import pytest

from app import SalonApp
from live_views import AddServiceDialog
from salon_pos.auth import AuthService
from salon_pos.repository import PostgresRepository
from test_backup_postgres import backup_client
from test_booking_gui import LocalApi, settle
from test_live import live_client, owner_headers


@pytest.mark.parametrize("fixture",["live_client","backup_client"])
def test_owner_adds_service_updates_price_and_keeps_transaction_price(fixture,request):
    client = request.getfixturevalue(fixture)
    owner = owner_headers(client)
    skills = client.get("/skills",headers=owner).json()
    skill = next(s for s in skills if s["jumlah_karyawan"])
    payload = dict(nama_layanan="  Perawatan baru  ",kategori=" Rambut ",id_skill_dibutuhkan=skill["id_skill"],
                   harga_dasar="125000.50",estimasi_durasi_menit=45)
    assert client.post("/layanan",headers=owner,json=dict(payload,id_skill_dibutuhkan=99999)).status_code == 422
    response = client.post("/layanan",headers=owner,json=payload)
    assert response.status_code == 201,response.text
    new = response.json()
    assert new["nama_layanan"] == "Perawatan baru" and new["kategori"] == "Rambut"
    id_ = new["id_layanan"]
    listed = client.get("/layanan").json()
    assert any(r["id_layanan"] == id_ for r in listed)
    assert listed == client.get("/catalog",headers=owner).json()["layanan"]
    body = dict(nama_lengkap="Harga transaksi",id_layanan=id_)
    preview = client.post("/live/preview",headers=owner,json=body).json()
    job = client.post("/live",headers=owner,json=dict(body,id_karyawan=preview["karyawan"]["id_karyawan"],
        harga_diharapkan="125000.50")).json()
    patch_url = f"/layanan/{id_}/harga"
    changed = client.patch(patch_url,headers=owner,json={"harga_dasar":"175000.75"})
    assert changed.status_code == 200,changed.text
    catalog = client.get("/catalog",headers=owner).json()
    assert Decimal(str(next(r for r in catalog["layanan"] if r["id_layanan"] == id_)["harga_dasar"])) == Decimal("175000.75")
    original = next(j for j in client.auth_repo.list_penugasan() if j["id_penugasan"] == job["id_penugasan"])
    assert original["harga_disepakati"] == original["total_tagihan"] == Decimal("125000.50")
    next_body = dict(body,nama_lengkap="Customer berikutnya")
    next_preview = client.post("/live/preview",headers=owner,json=next_body).json()
    assert Decimal(str(next_preview["layanan"]["harga_dasar"])) == Decimal("175000.75")
    next_staff = next_preview["karyawan"]["id_karyawan"]
    stale = client.post("/live",headers=owner,json=dict(next_body,id_karyawan=next_staff,harga_diharapkan="125000.50"))
    assert stale.status_code == 409 and "Harga layanan berubah" in stale.json()["detail"]
    accepted = client.post("/live",headers=owner,json=dict(next_body,id_karyawan=next_staff,harga_diharapkan="175000.75"))
    assert accepted.status_code == 201,accepted.text
    assert Decimal(str(accepted.json()["harga_disepakati"])) == Decimal("175000.75")
    if isinstance(client.auth_repo,PostgresRepository):
        fresh = PostgresRepository(client.auth_repo.dsn)
        assert fresh.get_layanan(id_)["harga_dasar"] == Decimal("175000.75")
        assert fresh.get_layanan(id_)["id_skill_dibutuhkan"] == skill["id_skill"]


def test_service_validation_and_owner_only(live_client):
    client = live_client
    owner = owner_headers(client)
    payload = dict(nama_layanan="Layanan",kategori="Hair",id_skill_dibutuhkan=1,harga_dasar="100000",estimasi_durasi_menit=30)
    for price in ("0","-1","abc","NaN","Infinity","10000000000","123.456"):
        assert client.post("/layanan",headers=owner,json=dict(payload,harga_dasar=price)).status_code == 422
        assert client.patch("/layanan/1/harga",headers=owner,json={"harga_dasar":price}).status_code == 422
    for changes in ({"nama_layanan":" "},{"kategori":" "},{"id_skill_dibutuhkan":9999},{"estimasi_durasi_menit":0}):
        assert client.post("/layanan",headers=owner,json=dict(payload,**changes)).status_code == 422
    assert client.patch("/layanan/99999/harga",headers=owner,json={"harga_dasar":"100"}).status_code == 404
    assert client.get("/skills").status_code == 401
    assert client.post("/layanan",json=payload).status_code == 401
    assert client.patch("/layanan/1/harga",json={"harga_dasar":"100"}).status_code == 401
    for username,role,staff in (("stylist","employee",2),("manager","manager",1)):
        AuthService(client.auth_repo).create_account(username,"CatalogTest123!",role,staff)
        token = client.post("/auth/login",json={"username":username,"password":"CatalogTest123!"}).json()["access_token"]
        headers = {"Authorization":"Bearer "+token}
        assert client.post("/layanan",headers=headers,json=payload).status_code == 403
        assert client.patch("/layanan/1/harga",headers=headers,json={"harga_dasar":"100"}).status_code == 403
        assert client.get("/skills",headers=headers).status_code == 403


@pytest.mark.parametrize("fixture",["live_client","backup_client"])
def test_service_without_matching_staff_is_visible(fixture,request):
    client = request.getfixturevalue(fixture)
    owner = owner_headers(client)
    if not isinstance(client.auth_repo,PostgresRepository):
        client.auth_repo.add_layanan(99,"Keahlian belum tersedia",99,100000)
    skill = next(s for s in client.get("/skills",headers=owner).json() if s["jumlah_karyawan"] == 0)
    response = client.post("/layanan",headers=owner,json=dict(nama_layanan="Belum ada staf",kategori="Perawatan",
        id_skill_dibutuhkan=skill["id_skill"],harga_dasar="80000",estimasi_durasi_menit=30))
    assert response.status_code == 201,response.text
    service_id = response.json()["id_layanan"]
    assert any(r["id_layanan"] == service_id for r in client.get("/catalog",headers=owner).json()["layanan"])
    preview = client.post("/live/preview",headers=owner,json={"nama_lengkap":"Customer tanpa staf","id_layanan":service_id})
    assert preview.status_code == 200 and preview.json()["karyawan"] is None


@pytest.mark.parametrize("fixture",["live_client","backup_client"])
def test_owner_service_gui_reaches_registration_and_database(fixture,request,tk_gc):
    client = request.getfixturevalue(fixture)
    api = LocalApi(client,owner_headers(client))
    app = SalonApp(api=api)
    errors = []
    app.report_callback_exception = lambda *args:errors.append(str(args[1]))
    try:
        settle(app,app.visible_page)
        app.show_page("Management")
        management = app.pages["Management"]
        management.tabs.select(2)
        settle(app,management)
        page = management.services
        page.add()
        dialog = page.dialog
        assert isinstance(dialog,AddServiceDialog)
        settle(app,dialog.page)
        dialog.submit_button.invoke()
        assert "wajib" in dialog.page.message.cget("text")
        for key,value in (("nama_layanan","Layanan GUI"),("kategori","Rambut"),("harga_dasar","99000.50")):
            dialog.fields[key].insert(0,value)
        supported = next(i for i,s in enumerate(dialog.skills) if s["jumlah_karyawan"])
        dialog.skill.current(supported)
        dialog.submit_button.invoke()
        settle(app,page)
        assert not dialog.winfo_exists()
        selected = page.table.tree.selection()[0]
        service_id = int(page.table.tree.item(selected,"values")[0])
        assert page.rows[str(service_id)]["nama_layanan"] == "Layanan GUI"
        app.geometry("1000x700")
        app.update()
        assert page.save_button.winfo_rooty()+page.save_button.winfo_height() <= app.winfo_rooty()+app.winfo_height()
        app.show_page("Live")
        live = app.pages["Live"]
        live.tabs.select(0)
        settle(app,live)
        index = next(i for i,r in enumerate(live.services) if r["id_layanan"] == service_id)
        live.service.current(index)
        live.name.insert(0,"Customer GUI katalog")
        live.confirm_button.invoke()
        settle(app,live)
        assert "99.000,50" in live.service.get()
        app.show_page("Management")
        settle(app,management)
        page.price.delete(0,"end")
        page.price.insert(0,"110000.25")
        page.save_button.invoke()
        settle(app,page)
        assert "Harga tersimpan" in page.message.cget("text")
        app.show_page("Live")
        settle(app,live)
        live.confirm_button.invoke()
        settle(app,live)
        assert "Harga layanan berubah" in live.message.cget("text")
        live.cancel_button.invoke()
        live.confirm_button.invoke()
        settle(app,live)
        assert "110.000,25" in live.service.get()
        live.confirm_button.invoke()
        settle(app,live)
        job = live.ongoing_rows[0]["layanan"][0]
        assert Decimal(str(job["harga_disepakati"])) == Decimal("110000.25")
        if isinstance(client.auth_repo,PostgresRepository):
            assert PostgresRepository(client.auth_repo.dsn).get_layanan(service_id)["harga_dasar"] == Decimal("110000.25")
        assert not errors,errors
    finally:
        app.destroy()
