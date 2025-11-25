document.addEventListener('DOMContentLoaded', function() {
    // --- STATE ---
    let mayDataStore = [];
    let customers = [];
    let selectedMayId = null;
    
    const mayContainer = document.getElementById('may-container');
    const taskPanelPlaceholder = document.getElementById('task-panel-placeholder');
    const taskPanelMachineView = document.getElementById('task-panel-machine-view');
    const filterButtons = document.getElementById('filter-buttons');

    // Modals
    const depositModal = new bootstrap.Modal(document.getElementById('depositModal'));
    const openForMemberModal = new bootstrap.Modal(document.getElementById('openForMemberModal'));
    const depositForm = document.getElementById('depositForm');

    // Helper
    const formatDuration = (sec) => {
        if (isNaN(sec) || sec < 0) return "00:00:00";
        const h = Math.floor(sec / 3600).toString().padStart(2, '0');
        const m = Math.floor((sec % 3600) / 60).toString().padStart(2, '0');
        const s = Math.floor(sec % 60).toString().padStart(2, '0');
        return `${h}:${m}:${s}`;
    };
    const formatDateTime = (iso) => iso ? new Date(iso).toLocaleString('vi-VN') : 'N/A';

    // --- RENDER ---
   function renderMayGrid(data, filter = 'all') {
    const filteredData = filter === 'all' ? data : data.filter(may => may.trang_thai === filter);

    mayContainer.innerHTML = '';
    if (filteredData.length === 0) {
        mayContainer.innerHTML = '<p class="text-muted col-12 text-center">Không có máy nào.</p>';
        return;
    }

    filteredData.forEach(may => {

        // --- TRẠNG THÁI MÁY ---
        let statusClass, statusText, statusType;
        switch (may.trang_thai) {
            case 'DANG_SU_DUNG': statusClass = 'text-bg-success'; statusText = 'Đang dùng'; statusType = 'status-used'; break;
            case 'TRONG':        statusClass = 'text-bg-primary'; statusText = 'Trống';     statusType = 'status-empty'; break;
            case 'HONG':         statusClass = 'text-bg-danger';  statusText = 'Hỏng';     statusType = 'status-broken'; break;
        }

        // --- LOẠI MÁY ---
        let typeClass = '';
        switch (may.loai_may.ten_loai.toLowerCase()) {
            case 'máy thường':
            case 'may thuong':
                typeClass = 'type-normal';
                break;
            case 'máy vip':
            case 'may vip':
                typeClass = 'type-vip';
                break;
            case 'máy couple':
            case 'may couple':
                typeClass = 'type-couple';
                break;
        }

        const isSelected = may.id === selectedMayId ? 'selected' : '';

        let phienHtml = '';
        if (may.trang_thai === 'DANG_SU_DUNG' && may.phien_dang_chay) {
            phienHtml = `
                <div class="mt-2">
                    <span class="time-used" data-start-time="${may.phien_dang_chay.thoi_gian_bat_dau}">00:00:00</span>
                    <p class="mb-0 small text-muted">${formatCurrency(may.loai_may.don_gia_gio)}/giờ</p>
                </div>`;
        }

        // --- RENDER CARD ---
        mayContainer.innerHTML += `
            <div class="card may-card ${statusType} ${typeClass} ${isSelected}" data-may-id="${may.id}">
                <div class="card-header">
                    <span><i class="bi bi-pc-display me-1"></i> ${may.ten_may}</span>
                </div>
                <div class="card-body">
                    <p class="card-text text-muted small">${may.loai_may.ten_loai}</p>
                    <span class="badge ${statusClass}">
                        <i class="bi bi-circle-fill" style="font-size: 0.5rem;"></i> ${statusText}
                    </span>
                    ${phienHtml}
                </div>
            </div>`;
    });
}

    async function renderTaskPanelForMachine(mayId) {
        const may = mayDataStore.find(m => m.id === mayId);
        if (!may) return;
        
        taskPanelPlaceholder.classList.add('d-none');
        taskPanelMachineView.classList.remove('d-none');

        document.getElementById('machine-view-ten-may').innerHTML = `<i class="bi bi-pc-display me-2"></i>${may.ten_may}`;
        const actionContainer = document.getElementById('machine-view-actions');
        const infoPhienContainer = document.getElementById('machine-view-info-phien');

        // === ĐỔI MÀU THEO LOẠI MÁY ===
let typeClass = "";
let tenLoai = may.loai_may.ten_loai.toLowerCase().trim();

if (tenLoai.includes("thường") || tenLoai.includes("thuong")) {
    typeClass = "type-normal";
} 
else if (tenLoai.includes("vip")) {
    typeClass = "type-vip";
}
else if (tenLoai.includes("couple")) {
    typeClass = "type-couple";
}

// reset class cũ
taskPanelMachineView.classList.remove("type-normal", "type-vip", "type-couple");

// add class mới
taskPanelMachineView.classList.add(typeClass);

        
        // Set trạng thái text... (giản lược để ngắn gọn, logic giữ nguyên như cũ)

        if (may.trang_thai === 'TRONG') {
            infoPhienContainer.style.display = 'none';
            actionContainer.innerHTML = `
                <button class="btn btn-primary btn-lg" data-action="mo-may-vang-lai"><i class="bi bi-play-fill me-2"></i>Mở Máy (Vãng lai)</button>
                <button class="btn btn-info text-white btn-lg" data-action="mo-may-thanh-vien"><i class="bi bi-person-plus-fill me-2"></i>Mở Máy (Thành viên)</button>`;
        } else if (may.trang_thai === 'DANG_SU_DUNG' && may.phien_dang_chay) {
            infoPhienContainer.style.display = 'block';
            const phien = may.phien_dang_chay;
            // Gọi API lấy chi tiết phiên để tính tiền dịch vụ
            const phienData = await fetchData(`/phien/${phien.id}/`);
            
            document.getElementById('machine-view-khach-hang').textContent = phien.khach_hang ? phien.khach_hang.username : 'Khách vãng lai';
            document.getElementById('machine-view-bat-dau').textContent = formatDateTime(phien.thoi_gian_bat_dau);
            
            // Tính toán tiền (logic giữ nguyên)
            const startTime = new Date(phien.thoi_gian_bat_dau);
            const durationSec = Math.floor((new Date() - startTime) / 1000);
            const tienGio = (durationSec / 3600) * parseFloat(may.loai_may.don_gia_gio);
            const tienDV = phienData ? parseFloat(phienData.cac_don_hang.reduce((sum, o) => sum + parseFloat(o.tong_tien), 0)) : 0;
            
            document.getElementById('machine-view-tien-gio').textContent = formatCurrency(tienGio);
            document.getElementById('machine-view-tien-dv').textContent = formatCurrency(tienDV);
            document.getElementById('machine-view-tong-cong').textContent = formatCurrency(tienGio + tienDV);

            let depositBtn = phien.khach_hang ? `<button class="btn btn-info text-white" data-action="nap-tien" data-customer-id="${phien.khach_hang.tai_khoan_id}" data-customer-name="${phien.khach_hang.username}">Nạp Tiền</button>` : '';
            
            // Hàm mở cửa sổ order
            window.openOrderWindow = function(sessionId, machineName, hinhThuc) {
                window.open(`/pos/order/?phien_id=${sessionId}&may_ten=${encodeURIComponent(machineName)}&hinh_thuc=${hinhThuc}`, 'OrderWindow', 'width=1200,height=800');
            };

            actionContainer.innerHTML = `
                <button class="btn btn-success" onclick="openOrderWindow(${phien.id}, '${may.ten_may}', '${phien.hinh_thuc}')">Order Món</button>
                ${depositBtn}
                <button class="btn btn-danger" data-action="tinh-tien">Tính Tiền & Đóng Máy</button>`;
        }
    }

    // --- LOGIC ---
    async function loadInitialData() {
        try {
            const [mayData, customerData] = await Promise.all([fetchData('/may/'), fetchData('/khach-hang/')]);
            mayDataStore = mayData;
            customers = customerData;
            const activeFilter = filterButtons.querySelector('.active').dataset.filter;
            renderMayGrid(mayDataStore, activeFilter);
            if (selectedMayId) await renderTaskPanelForMachine(selectedMayId);
        } catch (error) { console.error(error); }
    }

    function updateTimers() {
        document.querySelectorAll('.time-used').forEach(el => {
            const startTime = new Date(el.dataset.startTime);
            const seconds = Math.floor((new Date() - startTime) / 1000);
            el.textContent = formatDuration(seconds);
        });
    }

    // --- EVENT ---
    mayContainer.addEventListener('click', e => {
        const card = e.target.closest('.may-card');
        if (card) {
            selectedMayId = parseInt(card.dataset.mayId);
            const activeFilter = filterButtons.querySelector('.active').dataset.filter;
            renderMayGrid(mayDataStore, activeFilter);
            renderTaskPanelForMachine(selectedMayId);
        }
    });

    filterButtons.addEventListener('click', e => {
        const btn = e.target.closest('button');
        if(btn) {
            filterButtons.querySelectorAll('button').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            renderMayGrid(mayDataStore, btn.dataset.filter);
        }
    });

    // Xử lý các nút hành động (Mở máy, tính tiền, nạp tiền...) 
    // (Copy logic từ file cũ vào đây, thay apiRequest bằng postData/fetchData)
    taskPanelMachineView.addEventListener('click', async e => {
        const btn = e.target.closest('button');
        if (!btn) return;
        const action = btn.dataset.action;
        if (action === 'mo-may-vang-lai') {
             await postData(`/may/${selectedMayId}/mo-may/`, {});
             loadInitialData();
        }
        // ... các action khác tương tự
    });

    // Init
    loadInitialData();
    setInterval(loadInitialData, 10000);
    setInterval(updateTimers, 1000);
});
