document.addEventListener('DOMContentLoaded', function() {
    const shiftList = document.getElementById('shift-list');
    const filterForm = document.getElementById('filter-form');
    const reportPlaceholder = document.getElementById('report-placeholder');
    const reportView = document.getElementById('report-view');
    
    let shifts = []; let selectedShiftId = null;

    function renderShiftList(data) {
        shiftList.innerHTML = '';
        if (data.length === 0) { shiftList.innerHTML = '<p class="text-muted text-center p-4">Không có ca nào.</p>'; return; }
        data.forEach(ca => {
            const isActive = ca.id === selectedShiftId ? 'active' : '';
            shiftList.innerHTML += `<a href="#" class="list-group-item list-group-item-action ${isActive}" data-id="${ca.id}">
                <div class="d-flex w-100 justify-content-between"><h6 class="mb-1">Ca ${ca.loai_ca.ten_ca} - ${new Date(ca.ngay_lam_viec).toLocaleDateString('vi-VN')}</h6><small>${ca.nhan_vien.tai_khoan}</small></div>
                <small>Doanh thu: ${formatCurrency(ca.tong_doanh_thu_he_thong)}</small></a>`;
        });
    }

    async function renderReportDetail(shiftId) {
        if (!shiftId) { reportPlaceholder.classList.remove('d-none'); reportView.classList.add('d-none'); return; }
        reportPlaceholder.classList.add('d-none'); reportView.classList.remove('d-none');
        try {
            const data = await fetchData(`/bao-cao/ca/${shiftId}/`);
            document.getElementById('report-shift-name').textContent = `${data.loai_ca} - ${new Date(data.ngay_lam_viec).toLocaleDateString('vi-VN')}`;
            document.getElementById('report-revenue-time').textContent = formatCurrency(data.tong_tien_gio);
            document.getElementById('report-revenue-service').textContent = formatCurrency(data.tong_tien_dich_vu);
            document.getElementById('report-revenue-total').textContent = formatCurrency(data.tong_doanh_thu_he_thong);
            
            const tb = document.getElementById('report-service-details'); tb.innerHTML = '';
            data.chi_tiet_dich_vu.forEach(i => tb.innerHTML += `<tr><td>${i.mon__ten_mon}</td><td class="text-center">${i.so_luong_ban}</td><td class="text-end">${formatCurrency(i.doanh_thu)}</td></tr>`);
        } catch (e) { alert(e.message); }
    }

    async function loadShiftHistory() {
        const params = new URLSearchParams({ start_date: document.getElementById('start_date').value, end_date: document.getElementById('end_date').value });
        try { shifts = await fetchData(`/bao-cao/lich-su-ca/?${params}`); renderShiftList(shifts); }
        catch (e) { shiftList.innerHTML = '<p class="text-danger text-center p-4">Lỗi tải lịch sử.</p>'; }
    }

    filterForm.addEventListener('change', loadShiftHistory);
    shiftList.addEventListener('click', e => { e.preventDefault(); const item = e.target.closest('.list-group-item'); if(item) { selectedShiftId = parseInt(item.dataset.id); renderShiftList(shifts); renderReportDetail(selectedShiftId); } });
    
    document.getElementById('export-shift-excel-btn').addEventListener('click', () => {
        if(selectedShiftId) window.location.href = `${API_BASE_URL}/bao-cao/ca/${selectedShiftId}/xuat-excel/`;
    });

    loadShiftHistory();
});