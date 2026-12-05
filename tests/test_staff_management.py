import pytest
from test_backup_postgres import backup_client
from app import SalonApp
from live_views import StaffDialog, StaffSkillsDialog
from views import EmployeeAccountsPage
from salon_pos.client import SalonApi
from test_booking_gui import LocalApi, settle
from test_live import live_client, owner_headers


def exercise_staff(client):
    owner = owner_headers(client)
    def request(method, path, body=None, status=200, headers=owner):
        r = client.request(method,path,headers=headers,json=body)
        assert r.status_code == status,r.text
        return r.json()
    staff = request('POST','/staff',dict(nama='Baru',kontak='08123',role='Stylist',persentase_komisi=30),201)
    employee_id = staff['id_karyawan']
    assert employee_id in [r['id_karyawan'] for r in request('GET','/management/employees')]
    path = f'/staff/{employee_id}/skills'
    request('PUT',path,{'skills':{'1':'Senior'}})
    assert request('GET',path) == {'1':'Senior'}
    request('PUT',path,{'skills':{'9999':'Senior'}},422)
    assert request('GET',path) == {'1':'Senior'}
    request('PUT',path,{'skills':{}})
    assert request('GET',path) == {}
    account = request('POST','/accounts/employees',dict(username='baru',password='EmployeeTest123!',id_karyawan=employee_id),201)
    login = request('POST','/auth/login',dict(username='baru',password='EmployeeTest123!'))
    employee = {'Authorization':'Bearer '+login['access_token']}
    assert request('GET','/employee/me',headers=employee)['karyawan']['nama'] == 'Baru'
    request('POST','/staff',dict(nama='Forbidden',kontak='0',role='Stylist',persentase_komisi=30),403,employee)
    request('PUT',path,{'skills':{}},403,employee)
    request('PUT',path,{'skills':{'1':'Senior'}})
    body = dict(nama_lengkap='History',id_layanan=1)
    assert request('POST','/live/preview',body)['karyawan']['id_karyawan'] == employee_id
    job = request('POST','/live',dict(body,id_karyawan=employee_id),201)
    request('POST',f"/live/{job['id_transaksi']}/pay",{'metode':'QRIS'})
    request('POST',f"/live/{job['id_transaksi']}/close",{'reviews':[{'id_penugasan':job['id_penugasan'],'rating':5,'feedback':'Bagus'}]})
    before = request('GET',f'/management/employees/{employee_id}')
    request('PUT',path,{'skills':{}})
    edit = f'/accounts/employees/{employee_id}'
    request('PUT',edit,dict(username='owner',password='EmployeeNew123!'),409)
    request('PUT',edit,dict(username='baru2',password='short'),422)
    updated = request('PUT',edit,dict(username='baru2',password='EmployeeNew123!'))
    assert updated['id_user'] == account['id_user'] and updated['id_karyawan'] == employee_id
    assert request('GET',f'/management/employees/{employee_id}') == before
    request('GET','/auth/me',status=401,headers=employee)
    request('POST','/auth/login',dict(username='baru',password='EmployeeTest123!'),401)
    login = request('POST','/auth/login',dict(username='baru2',password='EmployeeNew123!'))
    assert login['user']['id_karyawan'] == employee_id
    new_headers = {'Authorization':'Bearer '+login['access_token']}
    assert request('GET','/employee/me',headers=new_headers)['pekerjaan'][0]['id_penugasan'] == job['id_penugasan']
    request('PUT',edit,dict(username='baru3',password=''))
    request('POST','/auth/login',dict(username='baru3',password='EmployeeNew123!'))
    return owner,employee_id


@pytest.mark.parametrize("fixture", ["live_client", "backup_client"])
def test_staff_api(fixture,request):
    exercise_staff(request.getfixturevalue(fixture))


def test_staff_gui(live_client,monkeypatch,tk_gc):
    owner = owner_headers(live_client)
    api = LocalApi(live_client,owner)
    monkeypatch.setattr(SalonApi,'request',lambda self,method,path,**kw: LocalApi(live_client,self.headers).request(method,path,**kw))
    app = SalonApp(api=api)
    try:
        app.show_page('Management')
        page = app.pages['Management'].employees
        app.pages['Management'].tabs.select(1)
        settle(app,page)
        dialog = StaffDialog(page,api,page.staff_saved)
        for key,value in [('nama','Karyawan Baru'),('kontak','08123')]:
            dialog.entries[key].insert(0,value)
        dialog.save()
        settle(app,page)
        row = next(i for i in page.people.tree.get_children() if page.people.tree.item(i,'values')[1] == 'Karyawan Baru')
        employee_id = int(page.people.tree.item(row,'values')[0])
        skills = StaffSkillsDialog(page,api,employee_id,'Karyawan Baru')
        settle(app,skills.page)
        skills.fields[1].set('Master')
        skills.save()
        settle(app,skills.page)
        assert live_client.auth_repo.staff_skills(employee_id) == {1:'Master'}
        skills.destroy()
        account = EmployeeAccountsPage(page,api,{'id_karyawan':employee_id,'nama':'Karyawan Baru'})
        account.pack()
        account.refresh()
        settle(app,account)
        for field,value in ((account.username,'gui_baru'),(account.password,'GuiEmployee123!'),(account.confirm,'GuiEmployee123!')):
            field.insert(0,value)
        account.submit()
        settle(app,account)
        assert account.existing_account
        account.username.delete(0,'end')
        account.username.insert(0,'gui_edit')
        account.submit()
        settle(app,account)
        login = live_client.post('/auth/login',json={'username':'gui_edit','password':'GuiEmployee123!'}).json()
        assert login['user']['id_karyawan'] == employee_id
        account.destroy()
        services = app.pages['Management'].services
        app.pages['Management'].tabs.select(2)
        settle(app,services)
        services.add()
        dialog = services.dialog
        settle(app,dialog.page)
        for key,value in (('nama_layanan','GUI Hapus'),('kategori','Hair'),('harga_dasar','50000')):
            dialog.fields[key].insert(0,value)
        dialog.submit()
        settle(app,services)
        service_id = int(services.table.tree.item(services.table.tree.selection()[0],'values')[0])
        services.edit_service()
        dialog = services.dialog
        settle(app,dialog.page)
        assert dialog.fields['nama_layanan'].get() == 'GUI Hapus'
        dialog.fields['nama_layanan'].delete(0,'end')
        dialog.fields['nama_layanan'].insert(0,'GUI Edit')
        dialog.submit()
        settle(app,services)
        assert services.rows[str(service_id)]['nama_layanan'] == 'GUI Edit'
        monkeypatch.setattr('live_views.messagebox.askyesno',lambda *a,**kw:True)
        services.delete_service()
        settle(app,services)
        assert str(service_id) not in services.rows

    finally:
        app.destroy()


def test_delete_and_edit_catalog(live_client):
    owner = owner_headers(live_client)
    api = LocalApi(live_client,owner)
    staff = api.request('POST','/staff',json=dict(nama='Hapus',kontak='081',role='Stylist',persentase_komisi=30))
    api.request('DELETE',f"/staff/{staff['id_karyawan']}")
    assert staff['id_karyawan'] not in [r['id_karyawan'] for r in api.request('GET','/management/employees')]
    body = dict(nama_layanan='Baru',kategori='Hair',id_skill_dibutuhkan=1,harga_dasar='50000',estimasi_durasi_menit=30)
    service = api.request('POST','/layanan',json=body)
    path = f"/layanan/{service['id_layanan']}"
    changed = api.request('PUT',path,json=dict(body,nama_layanan='Diubah',harga_dasar='75000'))
    assert changed['nama_layanan'] == 'Diubah'
    api.request('DELETE',path)
    assert service['id_layanan'] not in [r['id_layanan'] for r in api.request('GET','/layanan')]
    body = dict(nama_lengkap='Riwayat',id_layanan=1)
    person = api.request('POST','/live/preview',json=body)['karyawan']['id_karyawan']
    api.request('POST','/live',json=dict(body,id_karyawan=person))
    for path in (f'/staff/{person}','/layanan/1'):
        assert live_client.delete(path,headers=owner).status_code == 409
        assert live_client.delete(path).status_code == 401
    assert live_client.put('/layanan/1',headers=owner,json=dict(nama_layanan=' ',kategori='Hair',id_skill_dibutuhkan=1,harga_dasar=10,estimasi_durasi_menit=30)).status_code == 422
