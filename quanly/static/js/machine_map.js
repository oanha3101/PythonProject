
    function openOrderWindowForSession(sessionId, machineName, hinhThuc) {
        const url = `/pos/order/?phien_id=${sessionId}&may_ten=${encodeURIComponent(machineName)}&hinh_thuc=${hinhThuc}`;
        window.open(url, 'OrderWindow', 'width=1200,height=800,scrollbars=yes,resizable=yes');
    }

    document.addEventListener('DOMContentLoaded', function() {
        // --- STATE & SELECTORS ---
        let mayDataStore = [];
        let customers = [];
        let selectedMayId = null;
        
        const mayContainer = document.getElementById('may-container');
        const taskPanelPlaceholder = document.getElementById('task-panel-placeholder');
        const taskPanelMachineView = document.getElementById('task-panel-machine-view');
        const filterButtons = document.getElementById('filter-buttons');
        const API_BASE_URL = '/api';

        // NEW: search + filter + table
        const machineSearchInput = document.getElementById('machine-search-input');
        const machineTypeFilter = document.getElementById('machine-type-filter');
        const machineTableBody = document.getElementById('machine-table-body');
        const machineCountText = document.getElementById('machine-count-text');
        const btnViewGrid = document.getElementById('btn-view-grid');
        const btnViewList = document.getElementById('btn-view-list');
        const viewModeGrid = document.getElementById('view-mode-grid');
        const viewModeList = document.getElementById('view-mode-list');

        // Hàm chuyển đổi chế độ xem
        function switchViewMode(mode) {
            if (mode === 'grid') {
                viewModeGrid.classList.remove('d-none');
                viewModeList.classList.add('d-none');
                btnViewGrid.classList.add('active');
                btnViewList.classList.remove('active');
                localStorage.setItem('pos_machine_view_mode', 'grid');
            } else {
                viewModeGrid.classList.add('d-none');
                viewModeList.classList.remove('d-none');
                btnViewGrid.classList.remove('active');
                btnViewList.classList.add('active');
                localStorage.setItem('pos_machine_view_mode', 'list');
            }
        }

        // Bắt sự kiện click
        if (btnViewGrid && btnViewList) {
            btnViewGrid.addEventListener('click', () => switchViewMode('grid'));
            btnViewList.addEventListener('click', () => switchViewMode('list'));
        }

        // Khôi phục chế độ xem đã lưu (nếu có)
        const savedViewMode = localStorage.getItem('pos_machine_view_mode');
        if (savedViewMode) {
            switchViewMode(savedViewMode);
        }

        // Modals & Forms
        const depositModal = new bootstrap.Modal(document.getElementById('depositModal'));
        const openForMemberModal = new bootstrap.Modal(document.getElementById('openForMemberModal'));
        const depositForm = document.getElementById('depositForm');
        
        // --- END SHIFT MODAL ELEMENTS ---
        const ketThucCaBtn = document.getElementById('ket-thuc-ca-btn');
        const endShiftModalEl = document.getElementById('endShiftModal');
        const endShiftModal = endShiftModalEl ? new bootstrap.Modal(endShiftModalEl) : null;
        const endShiftForm = document.getElementById('endShiftForm');
        // ---

        // --- HELPER & API FUNCTIONS ---
        function getCookie(name) { let cV = null; if (document.cookie && document.cookie !== '') { const c = document.cookie.split(';'); for (let i = 0; i < c.length; i++) { const cK = c[i].trim(); if (cK.substring(0, name.length + 1) === (name + '=')) { cV = decodeURIComponent(cK.substring(name.length + 1)); break; } } } return cV; }
        const csrftoken = getCookie('csrftoken');
        const formatCurrency = (v) => Math.ceil(v || 0).toLocaleString('vi-VN') + ' VNĐ';
        const formatDateTime = (iso) => iso ? new Date(iso).toLocaleString('vi-VN') : 'N/A';
        const formatDuration = (sec) => {
            if (isNaN(sec) || sec < 0) return "00:00:00";
            const h = Math.floor(sec / 3600).toString().padStart(2, '0');
            const m = Math.floor((sec % 3600) / 60).toString().padStart(2, '0');
            const s = Math.floor(sec % 60).toString().padStart(2, '0');
            return `${h}:${m}:${s}`;
        };

        const apiRequest = async (url, options = {}) => {
            try {
                options.headers = { 'Content-Type': 'application/json', 'X-CSRFToken': csrftoken, ...options.headers };
                const response = await fetch(`${API_BASE_URL}${url}`, options);
                if (response.status === 204) return null;
                const result = await response.json();
                if (!response.ok) throw new Error(result.error || JSON.stringify(result));
                return result;
            } catch (e) { throw e; }
        };

        // Chuẩn hoá loại máy -> normal / vip / couple / other
        function normalizeType(tenLoai) {
            const loai = (tenLoai || '').toLowerCase();
            if (loai.includes('thường') || loai.includes('thuong')) return 'normal';
            if (loai.includes('vip')) return 'vip';
            if (loai.includes('couple')) return 'couple';
            return 'other';
        }

        function getActiveStatusFilter() {
            const activeBtn = filterButtons.querySelector('.active');
            return activeBtn ? activeBtn.dataset.filter : 'all';
        }

        // --- RENDER GRID ---
        function renderMayGrid(data) {
            mayContainer.innerHTML = '';
            if (!data || data.length === 0) {
                mayContainer.innerHTML = '<p class="text-muted col-12 text-center">Không có máy nào ở trạng thái này.</p>';
                return;
            }

            data.forEach(may => {
                let statusClass, statusText, statusType;
                switch (may.trang_thai) {
                    case 'DANG_SU_DUNG': 
                        statusClass = 'text-bg-success'; 
                        statusText = 'Đang dùng'; 
                        statusType = 'status-used';
                        break;
                    case 'TRONG': 
                        statusClass = 'text-bg-primary'; 
                        statusText = 'Trống'; 
                        statusType = 'status-empty';
                        break;
                    case 'HONG': 
                        statusClass = 'text-bg-danger'; 
                        statusText = 'Hỏng'; 
                        statusType = 'status-broken';
                        break;
                    default:
                        statusClass = 'text-bg-secondary';
                        statusText = 'Không rõ';
                        statusType = '';
                }

                // Phân loại loại máy -> class màu border
                let typeClass = "";
                const loai = (may.loai_may?.ten_loai || '').toLowerCase();
                if (loai.includes("thường") || loai.includes("thuong")) {
                    typeClass = "type-normal";
                } else if (loai.includes("vip")) {
                    typeClass = "type-vip";
                } else if (loai.includes("couple")) {
                    typeClass = "type-couple";
                }

                const isSelected = may.id === selectedMayId ? 'selected' : '';
                const card = document.createElement('div');
                card.className = `card may-card ${statusType} ${typeClass} ${isSelected}`;
                card.dataset.mayId = may.id;

                let phienHtml = '';
                if (may.trang_thai === 'DANG_SU_DUNG' && may.phien_dang_chay) {
                    phienHtml = `
                        <div class="mt-2">
                            <span class="time-used" data-start-time="${may.phien_dang_chay.thoi_gian_bat_dau}">00:00:00</span>
                            <p class="mb-0 small text-muted">${formatCurrency(may.loai_may.don_gia_gio)}/giờ</p>
                        </div>`;
                }

                card.innerHTML = `
                    <div class="card-header">
                        <span><i class="bi bi-pc-display me-1"></i> ${may.ten_may}</span>
                    </div>
                    <div class="card-body">
                        <p class="card-text text-muted small">${may.loai_may.ten_loai}</p>
                        <span class="badge ${statusClass}">
                            <i class="bi bi-circle-fill" style="font-size: 0.5rem;"></i>
                            ${statusText}
                        </span>
                        ${phienHtml}
                    </div>
                `;
                mayContainer.appendChild(card);
            });
        }

        // --- RENDER TABLE ---
        function renderMachineTable(data) {
            machineTableBody.innerHTML = '';
            if (!data || data.length === 0) {
                machineTableBody.innerHTML = `
                    <tr>
                        <td colspan="7" class="text-center text-muted py-4">
                            Không có máy nào phù hợp bộ lọc.
                        </td>
                    </tr>`;
                return;
            }

            const rowsHtml = data.map(may => {
                let statusClass, statusText;
                switch (may.trang_thai) {
                    case 'DANG_SU_DUNG':
                        statusClass = 'text-bg-success';
                        statusText = 'Đang dùng';
                        break;
                    case 'TRONG':
                        statusClass = 'text-bg-primary';
                        statusText = 'Trống';
                        break;
                    case 'HONG':
                        statusClass = 'text-bg-danger';
                        statusText = 'Hỏng';
                        break;
                    default:
                        statusClass = 'text-bg-secondary';
                        statusText = 'Không rõ';
                }

                let khach = '-';
                let start = '-';
                let duration = '-';
                let tienGio = 0;

                if (may.trang_thai === 'DANG_SU_DUNG' && may.phien_dang_chay) {
                    const phien = may.phien_dang_chay;
                    khach = phien.khach_hang ? phien.khach_hang.username : 'Khách vãng lai';
                    start = formatDateTime(phien.thoi_gian_bat_dau);
                    const startTime = new Date(phien.thoi_gian_bat_dau);
                    const seconds = Math.floor((new Date() - startTime) / 1000);
                    duration = `<span class="time-used" data-start-time="${phien.thoi_gian_bat_dau}">${formatDuration(seconds)}</span>`;
                    tienGio = (seconds / 3600) * parseFloat(may.loai_may.don_gia_gio);
                }

                return `
                    <tr data-may-id="${may.id}">
                        <td>${may.ten_may}</td>
                        <td>${may.loai_may?.ten_loai || ''}</td>
                        <td><span class="badge ${statusClass}">${statusText}</span></td>
                        <td>${khach}</td>
                        <td>${start}</td>
                        <td>${duration}</td> 
                        <td class="text-end">${formatCurrency(tienGio)}</td>
                    </tr>
                `;
            }).join('');

            machineTableBody.innerHTML = rowsHtml;
        }

        // --- APPLY FILTERS (status + type + search) ---
        function applyFiltersAndRender() {
            if (!mayDataStore) return;

            const statusFilter = getActiveStatusFilter();
            const typeFilter = machineTypeFilter ? machineTypeFilter.value : 'all';
            const term = machineSearchInput ? machineSearchInput.value.trim().toLowerCase() : '';

            let list = [...mayDataStore];

            // lọc theo trạng thái
            if (statusFilter !== 'all') {
                list = list.filter(may => may.trang_thai === statusFilter);
            }

            // lọc theo loại máy
            if (typeFilter !== 'all') {
                list = list.filter(may => normalizeType(may.loai_may?.ten_loai) === typeFilter);
            }

            // search tên máy
            if (term) {
                list = list.filter(may => (may.ten_may || '').toLowerCase().includes(term));
            }

            if (machineCountText) {
                machineCountText.textContent = `Tìm thấy ${list.length} máy`;
            }

            renderMayGrid(list);
            renderMachineTable(list);
        }

        function showTaskPanel(panelId) {
            taskPanelPlaceholder.classList.toggle('d-none', !!panelId);
            taskPanelMachineView.classList.toggle('d-none', panelId !== 'task-panel-machine-view');
        }

        async function renderTaskPanelForMachine(mayId) {
            const may = mayDataStore.find(m => m.id === mayId);
            if (!may) return;

            const actionContainer = document.getElementById('machine-view-actions');
            const infoPhienContainer = document.getElementById('machine-view-info-phien');

            document.getElementById('machine-view-ten-may').innerHTML = `<i class="bi bi-pc-display me-2"></i>${may.ten_may}`;
            
            let statusBadge;
            if (may.trang_thai === 'DANG_SU_DUNG') {
                statusBadge = '<span class="badge text-bg-success"><i class="bi bi-circle-fill" style="font-size: 0.5rem;"></i> Đang dùng</span>';
            } else if (may.trang_thai === 'TRONG') {
                statusBadge = '<span class="badge text-bg-primary"><i class="bi bi-circle-fill" style="font-size: 0.5rem;"></i> Trống</span>';
            } else {
                statusBadge = '<span class="badge text-bg-danger"><i class="bi bi-circle-fill" style="font-size: 0.5rem;"></i> Hỏng</span>';
            }
            document.getElementById('machine-view-trang-thai').innerHTML = statusBadge;
            
            actionContainer.innerHTML = '';

            if (may.trang_thai === 'TRONG') {
                infoPhienContainer.style.display = 'none';
                actionContainer.innerHTML = `
                    <button class="btn btn-primary btn-lg" data-action="mo-may-vang-lai"><i class="bi bi-play-fill me-2"></i>Mở Máy (Vãng lai)</button>
                    <button class="btn btn-info text-white btn-lg" data-action="mo-may-thanh-vien"><i class="bi bi-person-plus-fill me-2"></i>Mở Máy (Thành viên)</button>
                `;
            } else if (may.trang_thai === 'DANG_SU_DUNG' && may.phien_dang_chay) {
                const phien = may.phien_dang_chay;
                const phienData = await apiRequest(`/phien/${phien.id}/`);
                
                infoPhienContainer.style.display = 'block';
                document.getElementById('machine-view-khach-hang').textContent = phien.khach_hang ? phien.khach_hang.username : 'Khách vãng lai';
                document.getElementById('machine-view-bat-dau').textContent = formatDateTime(phien.thoi_gian_bat_dau);
                
                const startTime = new Date(phien.thoi_gian_bat_dau);
                const durationSec = Math.floor((new Date() - startTime) / 1000);
                const tienGio = (durationSec / 3600) * parseFloat(may.loai_may.don_gia_gio);
                const tienDV = phienData ? parseFloat(phienData.cac_don_hang.reduce((sum, order) => sum + parseFloat(order.tong_tien), 0)) : 0;
                const tienGiamGiaPhien = phienData ? parseFloat(phienData.tong_tien_giam_gia_phien) : 0;
                
                document.getElementById('machine-view-tien-gio').textContent = formatCurrency(tienGio);
                document.getElementById('machine-view-tien-dv').textContent = formatCurrency(tienDV);
                document.getElementById('machine-view-tien-giam-gia').textContent = `- ${formatCurrency(tienGiamGiaPhien)}`;
                document.getElementById('machine-view-tong-cong').textContent = formatCurrency(tienGio + tienDV);

                let depositButtonHtml = `<button class="btn btn-info text-white" disabled><i class="bi bi-cash-stack me-2"></i>Nạp Tiền</button>`;
                if (phien.khach_hang) {
                    depositButtonHtml = `<button class="btn btn-info text-white" data-action="nap-tien" data-customer-id="${phien.khach_hang.tai_khoan_id}" data-customer-name="${phien.khach_hang.username}"><i class="bi bi-cash-stack me-2"></i>Nạp Tiền</button>`;
                }

                actionContainer.innerHTML = `
                    <button class="btn btn-success" onclick="openOrderWindowForSession(${phien.id}, '${may.ten_may}', '${phien.hinh_thuc}')"><i class="bi bi-cup-straw me-2"></i>Order Món</button>
                    ${depositButtonHtml}
                    <button class="btn btn-danger" data-action="tinh-tien"><i class="bi bi-x-circle me-2"></i>Tính Tiền & Đóng Máy</button>`;
            } else {
                infoPhienContainer.style.display = 'none';
                actionContainer.innerHTML = `<div class="alert alert-danger">Máy đang hỏng</div>`;
            }
            showTaskPanel('task-panel-machine-view');
        }

        async function loadInitialData() {
            try {
                const [mayData, customerData] = await Promise.all([
                    apiRequest('/may/'),
                    apiRequest('/khach-hang/')
                ]);
                mayDataStore = mayData;
                customers = customerData;
                applyFiltersAndRender();
                if (selectedMayId) await renderTaskPanelForMachine(selectedMayId);
            } catch (error) {
                mayContainer.innerHTML = `<div class="alert alert-danger">Lỗi kết nối: ${error.message}</div>`;
            }
        }

        function updateTimers() {
            document.querySelectorAll('.time-used').forEach(el => {
                const startTime = new Date(el.dataset.startTime);
                const seconds = Math.floor((new Date() - startTime) / 1000);
                el.textContent = formatDuration(seconds);
                
                if (selectedMayId && mayDataStore.length > 0) {
                    const may = mayDataStore.find(m => m.id === selectedMayId);
                    if (may && may.trang_thai === 'DANG_SU_DUNG' && may.phien_dang_chay) {
                        const phien = may.phien_dang_chay;
                        if(new Date(phien.thoi_gian_bat_dau).getTime() === startTime.getTime()) {
                            const tienGio = (seconds / 3600) * parseFloat(may.loai_may.don_gia_gio);
                            
                            const tienDvText = document.getElementById('machine-view-tien-dv').textContent;
                            const tienDV = parseFloat(tienDvText.replace(/[^\d,\.-]/g, '')) || 0;
                            
                            document.getElementById('machine-view-tien-gio').textContent = formatCurrency(tienGio);
                            document.getElementById('machine-view-tong-cong').textContent = formatCurrency(tienGio + tienDV);
                        }
                    }
                }
            });
        }

        // --- EVENT HANDLERS ---
        mayContainer.addEventListener('click', e => {
            const card = e.target.closest('.may-card');
            if (card) {
                selectedMayId = parseInt(card.dataset.mayId);
                applyFiltersAndRender();
                renderTaskPanelForMachine(selectedMayId);
            }
        });
        
        filterButtons.addEventListener('click', e => {
            const button = e.target.closest('button');
            if(button) {
                filterButtons.querySelectorAll('button').forEach(btn => btn.classList.remove('active'));
                button.classList.add('active');
                applyFiltersAndRender();
            }
        });

        // NEW: click trên bảng cũng chọn máy
        machineTableBody.addEventListener('click', e => {
            const row = e.target.closest('tr[data-may-id]');
            if (!row) return;
            selectedMayId = parseInt(row.dataset.mayId);
            applyFiltersAndRender();
            renderTaskPanelForMachine(selectedMayId);

            // scroll tới card tương ứng
            const card = mayContainer.querySelector(`.may-card[data-may-id="${selectedMayId}"]`);
            if (card) {
                card.scrollIntoView({ behavior: 'smooth', block: 'center' });
            }
        });

        // NEW: search & filter type
        if (machineSearchInput) {
            machineSearchInput.addEventListener('input', applyFiltersAndRender);
        }
        if (machineTypeFilter) {
            machineTypeFilter.addEventListener('change', applyFiltersAndRender);
        }

        taskPanelMachineView.addEventListener('click', async e => {
            const button = e.target.closest('button');
            if (!button) return;
            const action = button.dataset.action;
            const may = mayDataStore.find(m => m.id === selectedMayId);
            if (!may) return;

            if (action === 'mo-may-vang-lai') {
                if (!confirm('Mở máy cho khách vãng lai?')) return;
                try {
                    const result = await apiRequest(`/may/${selectedMayId}/mo-may/`, { method: 'POST', body: JSON.stringify({}) });
                    alert(result.success);
                    await loadInitialData();
                } catch (error) { alert(`Lỗi: ${error.message}`); }
            } else if (action === 'mo-may-thanh-vien') {
                document.getElementById('open-member-machine-id').value = selectedMayId;
                document.getElementById('open-member-machine-name').textContent = may.ten_may;
                document.getElementById('member-search-input').value = '';
                document.getElementById('member-search-results').innerHTML = '';
                openForMemberModal.show();
            } else if (action === 'nap-tien') {
                document.getElementById('deposit-modal-customer-id').value = button.dataset.customerId;
                document.getElementById('deposit-modal-customer-name').textContent = button.dataset.customerName;
                depositForm.reset();
                document.getElementById('deposit-modal-error').classList.add('d-none');
                depositModal.show();
            } else if (action === 'tinh-tien' && may.phien_dang_chay) {
                const phienId = may.phien_dang_chay.id;
                if (!confirm(`Tính tiền và đóng máy ${may.ten_may}?`)) return;
                try {
                    const result = await apiRequest(`/phien/${phienId}/ket-thuc/`, { method: 'POST' });
                    alert(`Đã kết thúc phiên thành công!\nTổng hóa đơn: ${formatCurrency(result.hoa_don.tong_tien)}\nGiảm giá: ${formatCurrency(result.hoa_don.tien_giam_gia)}`);
                    selectedMayId = null;
                    showTaskPanel(null);
                    location.reload();
                } catch (error) { alert(`Lỗi: ${error.message}`); }
            }
        });

        depositForm.addEventListener('submit', async e => {
            e.preventDefault();
            const customerId = document.getElementById('deposit-modal-customer-id').value;
            const amount = document.getElementById('deposit-modal-amount').value;
            const errorDiv = document.getElementById('deposit-modal-error');
            try {
                await apiRequest(`/khach-hang/${customerId}/nap-tien/`, { method: 'POST', body: JSON.stringify({ so_tien: amount }) });
                depositModal.hide();
                alert(`Nạp ${formatCurrency(amount)} thành công!`);
                location.reload();
            } catch (error) {
                errorDiv.textContent = error.message;
                errorDiv.classList.remove('d-none');
            }
        });

        document.getElementById('member-search-input').addEventListener('input', e => {
            const searchTerm = e.target.value.toLowerCase();
            const resultsContainer = document.getElementById('member-search-results');
            resultsContainer.innerHTML = '';
            if (!searchTerm) return;
            const filtered = customers.filter(c => c.username.toLowerCase().includes(searchTerm));
            filtered.forEach(c => {
                resultsContainer.innerHTML += `<a href="#" class="list-group-item list-group-item-action member-select-item" data-id="${c.tai_khoan_id}" data-name="${c.username}">${c.username} - ${formatCurrency(c.so_du)}</a>`;
            });
        });

        document.getElementById('member-search-results').addEventListener('click', async e => {
            e.preventDefault();
            const item = e.target.closest('.member-select-item');
            if (item) {
                const customerId = item.dataset.id;
                const customerName = item.dataset.name;
                const machineId = document.getElementById('open-member-machine-id').value;
                if (!confirm(`Mở máy cho thành viên "${customerName}"?`)) return;
                try {
                    const result = await apiRequest(`/may/${machineId}/mo-may/`, { method: 'POST', body: JSON.stringify({ khach_hang_id: customerId }) });
                    openForMemberModal.hide();
                    alert(result.success);
                    await loadInitialData();
                } catch (error) { alert(`Lỗi: ${error.message}`); }
            }
        });

        window.addEventListener('message', (event) => {
            if (event.data === 'order_successful') {
                location.reload();
            }
        });

        function initialize() {
            loadInitialData();
            setInterval(loadInitialData, 30000);
            setInterval(updateTimers, 1000);
        }
        initialize();
        
        // *** NÚT KẾT THÚC CA ***
        const endShiftBtn = document.getElementById('ket-thuc-ca-btn');
        async function endShift() {
            if (!endShiftBtn) return;
            if (!confirm('Bạn có chắc chắn muốn kết thúc ca làm việc hiện tại không?')) return;

            endShiftBtn.disabled = true;
            endShiftBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang kết thúc...';

            try {
                const response = await fetch(`${API_BASE_URL}/ca/ket-thuc/`, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrftoken},
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.error || JSON.stringify(data));
                
                alert(data.success || "Đã kết thúc ca làm việc thành công!");
                location.reload();
            } catch (err) {
                alert("Lỗi kết thúc ca: " + err.message);
                endShiftBtn.disabled = false;
                endShiftBtn.innerHTML = '<i class="bi bi-door-closed-fill me-2"></i>Kết Thúc Ca';
            }
        }

        if(endShiftBtn) {
            endShiftBtn.addEventListener('click', endShift);
        }
    });
