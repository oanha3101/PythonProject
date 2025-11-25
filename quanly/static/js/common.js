const API_BASE_URL = '/pos/api';

function getCookie(name) {
    let cV = null;
    if (document.cookie && document.cookie !== '') {
        const c = document.cookie.split(';');
        for (let i = 0; i < c.length; i++) {
            const cK = c[i].trim();
            if (cK.substring(0, name.length + 1) === (name + '=')) {
                cV = decodeURIComponent(cK.substring(name.length + 1));
                break;
            }
        }
    }
    return cV;
}

const formatCurrency = (v) => Math.ceil(v || 0).toLocaleString('vi-VN', { style: 'currency', currency: 'VND' }).replace(' VNĐ', ' VNĐ');

const postData = async (relativeUrl, data) => {
    const response = await fetch(`${API_BASE_URL}${relativeUrl}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCookie('csrftoken') },
        body: JSON.stringify(data)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Lỗi Server.');
    return result;
};

const fetchData = async (relativeUrl) => {
    const response = await fetch(`${API_BASE_URL}${relativeUrl}`);
    if (!response.ok) throw new Error('Lỗi tải dữ liệu.');
    return await response.json();
};

function showToast(msg, type="success") {
    const toastEl = document.getElementById("globalToast");
    const msgEl = document.getElementById("globalToastMsg");
    if(!toastEl) return;

    toastEl.classList.remove("bg-success", "bg-danger", "bg-warning");
    if (type === "error") toastEl.classList.add("bg-danger");
    else toastEl.classList.add("bg-success");

    msgEl.textContent = msg;
    const t = new bootstrap.Toast(toastEl);
    t.show();
}

document.addEventListener('DOMContentLoaded', function() {
    const caLamViecInfo = document.getElementById('ca-lam-viec-info');
    const ketThucCaBtn = document.getElementById('ket-thuc-ca-btn');
    const startShiftModalEl = document.getElementById('startShiftModal');
    const startShiftModal = startShiftModalEl ? new bootstrap.Modal(startShiftModalEl) : null;
    const endShiftModalEl = document.getElementById('endShiftModal');
    const endShiftModal = endShiftModalEl ? new bootstrap.Modal(endShiftModalEl) : null;
    const debtCountBtn = document.getElementById('debt-count-btn');

    async function updateCaInfo() {
        if(!caLamViecInfo) return;
        try {
            const currentShift = await fetchData('/ca/hien-tai/');
            if (startShiftModal && startShiftModalEl.classList.contains('show')) startShiftModal.hide();
            const startTime = new Date(currentShift.thoi_gian_bat_dau_thuc_te);
            caLamViecInfo.innerHTML = `
                <div class="d-flex flex-wrap align-items-center gap-4">
                  <div class="d-flex align-items-center gap-2"><i class="bi bi-clock-fill text-success"></i><span><strong>Ca:</strong> <span class="text-primary">${currentShift.loai_ca.ten_ca}</span></span></div>
                  <div class="d-flex align-items-center gap-2"><i class="bi bi-person-fill"></i><span><strong>NV:</strong> ${currentShift.nhan_vien.tai_khoan}</span></div>
                  <div class="d-flex align-items-center gap-2"><i class="bi bi-calendar-check"></i><span><strong>Bắt đầu:</strong> ${startTime.toLocaleTimeString('vi-VN')}</span></div>
                  <div class="d-flex align-items-center gap-2"><i class="bi bi-cash-coin"></i><span><strong>Tổng thu:</strong> <span class="text-danger fw-bold">${formatCurrency(currentShift.tong_thu_hien_tai)}</span></span></div>
                </div>`;
            if(ketThucCaBtn) ketThucCaBtn.classList.remove('d-none');
            if(debtCountBtn) debtCountBtn.disabled = false;
        } catch (error) {
            caLamViecInfo.innerHTML = `
                <div class="alert alert-warning py-2 px-3 mb-0 d-flex align-items-center gap-3">
                  <i class="bi bi-exclamation-triangle-fill fs-5"></i><span class="fw-semibold">Chưa bắt đầu ca!</span>
                  <button class="btn btn-primary btn-sm ms-auto" id="manual-start-shift-btn"><i class="bi bi-play-fill"></i> Bắt Đầu</button>
                </div>`;
            if(ketThucCaBtn) ketThucCaBtn.classList.add('d-none');
            if(debtCountBtn) debtCountBtn.disabled = true;
            const btn = document.getElementById('manual-start-shift-btn');
            if(btn) btn.addEventListener('click', openStartShiftModal);
        }
    }

    async function openStartShiftModal() {
        const selectEl = document.getElementById('loai_ca_id');
        if(!selectEl) return;
        selectEl.innerHTML = '<option value="">Đang tải...</option>';
        try {
            const shiftTypes = await fetchData('/loai-ca/');
            selectEl.innerHTML = '<option value="" disabled selected>-- Chọn ca làm việc --</option>';
            shiftTypes.forEach(type => selectEl.innerHTML += `<option value="${type.id}">${type.ten_ca} (${type.gio_bat_dau} - ${type.gio_ket_thuc})</option>`);
            if (startShiftModal) startShiftModal.show();
        } catch (error) { alert("Lỗi: " + error.message); }
    }

    const startShiftForm = document.getElementById('startShiftForm');
    if (startShiftForm) {
        startShiftForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const data = { loai_ca_id: document.getElementById('loai_ca_id').value, tien_mat_ban_dau: document.getElementById('tien_mat_ban_dau').value };
            try { await postData('/ca/bat-dau/', data); window.location.reload(); }
            catch (error) { document.getElementById('start-shift-error').textContent = error.message; document.getElementById('start-shift-error').classList.remove('d-none'); }
        });
    }

    if (ketThucCaBtn) {
        ketThucCaBtn.addEventListener('click', async () => {
            try {
                const currentShift = await fetchData('/ca/hien-tai/');
                const tienDau = parseFloat(currentShift.tien_mat_ban_dau) || 0;
                const tongThu = parseFloat(currentShift.tong_thu_hien_tai) || 0;
                document.getElementById('end-shift-name').textContent = currentShift.loai_ca ? currentShift.loai_ca.ten_ca : 'Ca hiện tại';
                document.getElementById('end-shift-cash-start').textContent = formatCurrency(tienDau);
                document.getElementById('end-shift-revenue').textContent = formatCurrency(tongThu);
                document.getElementById('end-shift-theoretical-total').textContent = formatCurrency(tienDau + tongThu);
                document.getElementById('end-shift-actual-cash').value = tienDau + tongThu;
                if (endShiftModal) endShiftModal.show();
            } catch (err) { alert('Lỗi tải ca.'); }
        });
    }

    const endShiftForm = document.getElementById('endShiftForm');
    if (endShiftForm) {
        endShiftForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const btn = endShiftForm.querySelector('button[type="submit"]'); btn.disabled = true;
            try { await postData('/ca/ket-thuc/', { tien_mat_thuc_te: parseFloat(document.getElementById('end-shift-actual-cash').value) || 0 }); document.getElementById('logout-form').submit(); }
            catch (error) { alert(error.message); btn.disabled = false; }
        });
    }

    function applyOffsets(){
        const topBar = document.querySelector('.top-bar');
        const neonNav = document.querySelector('nav.neon-nav');
        const main = document.querySelector('.main-content');
        const th = topBar ? topBar.offsetHeight : 0;
        const nh = neonNav ? neonNav.offsetHeight : 0;
        document.documentElement.style.setProperty('--topbar-h', th + 'px');
        document.documentElement.style.setProperty('--nav-h', nh + 'px');
        if (main) main.style.marginTop = `calc(${th}px + ${nh}px)`;
    }
    window.addEventListener('resize', applyOffsets);
    applyOffsets();
    updateCaInfo(); setInterval(updateCaInfo, 30000);
});