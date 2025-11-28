
document.addEventListener('DOMContentLoaded', function() {
    // --- KHAI BÁO BIẾN ---
    const inventoryGrid = document.getElementById('inventory-grid');
    const searchInput = document.getElementById('inventory-search');
    const progressBar = document.getElementById('inventory-progress-bar');
    const progressText = document.getElementById('inventory-progress-text');
    const submitBtn = document.getElementById('submit-inventory-btn');

    const API_BASE_URL = '/pos/api';
    let inventoryData = [];

    // --- CSRF & API ---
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

    const postData = async (relativeUrl, data) => {
        const response = await fetch(`${API_BASE_URL}${relativeUrl}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken')
            },
            body: JSON.stringify(data)
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || 'Lỗi không xác định.');
        return result;
    };

    // --- RENDER DẠNG BẢNG ---
    function renderInventory(data) {
        if (!data || data.length === 0) {
            inventoryGrid.innerHTML =
                '<p class="text-muted text-center col-12">Không tìm thấy hàng hóa nào.</p>';
            updateProgress();
            return;
        }

        let html = `
            <div class="inventory-table-wrapper">
                <div class="table-responsive">
                    <table class="table table-dark table-hover align-middle inventory-table">
                        <thead>
                            <tr>
                                <th class="text-center" style="width: 60px;">#</th>
                                <th>Tên nguyên liệu</th>
                                <th class="text-center" style="width: 120px;">Đơn vị</th>
                                <th class="text-end" style="width: 130px;">SL hệ thống</th>
                                <th class="text-end" style="width: 140px;">SL thực tế</th>
                                <th class="text-center" style="width: 120px;">Đã kiểm tra</th>
                            </tr>
                        </thead>
                        <tbody>
        `;

        data.forEach((item, index) => {
            html += `
                <tr class="inventory-row"
                    data-id="${item.id}"
                    data-name="${item.ten_nguyen_lieu.toLowerCase()}">
                    <td class="text-center">${index + 1}</td>
                    <td>
                        <div class="fw-semibold">${item.ten_nguyen_lieu}</div>
                    </td>
                    <td class="text-center">
                        <span class="badge bg-indigo-500 bg-gradient">
                            ${item.don_vi_tinh}
                        </span>
                    </td>
                    <td class="text-end text-info">
                        ${item.so_luong_ton}
                    </td>
                    <td class="text-end">
                        <input type="number"
                               class="form-control form-control-sm physical-count"
                               min="0" step="any"
                               value="${item.so_luong_ton}">
                    </td>
                    <td class="text-center">
                        <input class="form-check-input check-inventory" type="checkbox">
                    </td>
                </tr>
            `;
        });

        html += `
                        </tbody>
                    </table>
                </div>
            </div>
        `;

        inventoryGrid.innerHTML = html;
        updateProgress();
    }

    // --- TIẾN ĐỘ ---
    function updateProgress() {
        const rows = inventoryGrid.querySelectorAll('.inventory-row');
        const checkedRows = inventoryGrid.querySelectorAll('.inventory-row.checked-item');

        const totalItems = rows.length;
        const checkedItems = checkedRows.length;

        progressText.textContent = `${checkedItems}/${totalItems}`;

        const percentage = totalItems > 0 ? (checkedItems / totalItems) * 100 : 0;
        progressBar.style.width = `${percentage}%`;
        progressBar.textContent = `${Math.round(percentage)}%`;

        submitBtn.disabled = (checkedItems !== totalItems || totalItems === 0);
    }

    // --- LOAD DATA ---
    async function loadInventoryData() {
        try {
            const response = await fetch(`${API_BASE_URL}/kho/nguyen-lieu/`);
            if (!response.ok) throw new Error('Lỗi tải dữ liệu kho.');
            inventoryData = await response.json();
            renderInventory(inventoryData);
        } catch (error) {
            inventoryGrid.innerHTML = `
                <div class="alert alert-danger col-12">${error.message}</div>
            `;
        }
    }

    // --- SEARCH THEO TÊN ---
    searchInput.addEventListener('input', () => {
        const searchTerm = searchInput.value.toLowerCase();
        const rows = inventoryGrid.querySelectorAll('.inventory-row');

        rows.forEach(row => {
            const itemName = row.dataset.name || '';
            row.style.display = itemName.includes(searchTerm) ? '' : 'none';
        });

        updateProgress();
    });

    // --- CHECK/UNCHECK 1 DÒNG ---
    inventoryGrid.addEventListener('change', e => {
        if (e.target.classList.contains('check-inventory')) {
            const row = e.target.closest('.inventory-row');
            row.classList.toggle('checked-item', e.target.checked);
            updateProgress();
        }
    });

    // --- SUBMIT BÁO CÁO ---
    submitBtn.addEventListener('click', async () => {
        if (!confirm('Bạn có chắc muốn gửi báo cáo kiểm kê? Hành động này không thể hoàn tác.')) return;

        const items = [];
        inventoryGrid.querySelectorAll('.inventory-row.checked-item').forEach(row => {
            items.push({
                nguyen_lieu_id: parseInt(row.dataset.id),
                ton_thuc_te: parseFloat(row.querySelector('.physical-count').value) || 0
            });
        });

        if (items.length === 0) {
            alert("Bạn chưa kiểm kê hàng hóa nào.");
            return;
        }

        const spinner = submitBtn.querySelector('.spinner-border');
        const btnText = submitBtn.querySelector('.btn-text');

        submitBtn.disabled = true;
        spinner.classList.remove('d-none');
        btnText.textContent = 'Đang gửi...';

        try {
            const result = await postData('/kho/kiem-ke/', { items });
            alert(result.success);

            // Khóa form sau khi gửi thành công
            searchInput.disabled = true;
            inventoryGrid.querySelectorAll('input').forEach(input => input.disabled = true);

            submitBtn.innerHTML = '<i class="bi bi-check-circle-fill me-2"></i>Đã Gửi Báo Cáo';
            submitBtn.classList.remove('btn-primary');
            submitBtn.classList.add('btn-success');
        } catch (error) {
            alert(`Lỗi: ${error.message}`);
            submitBtn.disabled = false;
            btnText.textContent = 'Gửi Báo Cáo';
        } finally {
            spinner.classList.add('d-none');
        }
    });

    // --- KHỞI CHẠY ---
    loadInventoryData();
});