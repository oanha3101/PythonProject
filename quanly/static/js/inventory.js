document.addEventListener('DOMContentLoaded', function() {
    const inventoryGrid = document.getElementById('inventory-grid');
    const searchInput = document.getElementById('inventory-search');
    const progressBar = document.getElementById('inventory-progress-bar');
    const progressText = document.getElementById('inventory-progress-text');
    const submitBtn = document.getElementById('submit-inventory-btn');
    
    function renderInventory(data) {
        inventoryGrid.innerHTML = '';
        data.forEach(item => {
            const card = document.createElement('div');
            card.className = 'card inventory-card'; card.dataset.id = item.id; card.dataset.name = item.ten_nguyen_lieu.toLowerCase();
            card.innerHTML = `
                <div class="card-body"><div class="row align-items-center">
                    <div class="col"><h5 class="card-title mb-1">${item.ten_nguyen_lieu}</h5><p class="card-text text-muted mb-2">ĐVT: ${item.don_vi_tinh}</p>
                    <div class="form-check"><input class="form-check-input check-inventory" type="checkbox" id="check-${item.id}"><label class="form-check-label" for="check-${item.id}">Đã kiểm tra</label></div></div>
                    <div class="col-auto" style="max-width: 120px;"><label class="form-label text-center d-block small">Số lượng</label><input type="number" class="form-control physical-count" min="0" step="any" value="${item.so_luong_ton}"></div>
                </div></div>`;
            inventoryGrid.appendChild(card);
        });
        updateProgress();
    }

    function updateProgress() {
        const total = inventoryGrid.querySelectorAll('.inventory-card').length;
        const checked = inventoryGrid.querySelectorAll('.inventory-card.checked-item').length;
        progressText.textContent = `${checked}/${total}`;
        progressBar.style.width = `${total > 0 ? (checked / total) * 100 : 0}%`;
        submitBtn.disabled = (checked !== total || total === 0);
    }

    async function loadInventoryData() {
        try { const data = await fetchData('/kho/nguyen-lieu/'); renderInventory(data); }
        catch (e) { inventoryGrid.innerHTML = `<div class="alert alert-danger col-12">${e.message}</div>`; }
    }

    inventoryGrid.addEventListener('change', e => {
        if (e.target.classList.contains('check-inventory')) {
            e.target.closest('.inventory-card').classList.toggle('checked-item', e.target.checked);
            updateProgress();
        }
    });

    submitBtn.addEventListener('click', async () => {
        if (!confirm('Gửi báo cáo?')) return;
        const items = [];
        inventoryGrid.querySelectorAll('.inventory-card.checked-item').forEach(c => items.push({ nguyen_lieu_id: parseInt(c.dataset.id), ton_thuc_te: parseFloat(c.querySelector('.physical-count').value) || 0 }));
        try { await postData('/kho/kiem-ke/', { items }); alert('Thành công!'); window.location.reload(); }
        catch (e) { alert(e.message); }
    });

    loadInventoryData();
});