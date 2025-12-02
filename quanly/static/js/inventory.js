document.addEventListener("DOMContentLoaded", () => {
    /* ================= KHAI BÁO BIẾN & CẤU HÌNH ================= */
    const tableBody = document.getElementById("inventory-table-body");
    const searchInput = document.getElementById("inventory-search");
    const progressBar = document.getElementById("inventory-progress-bar");
    const progressText = document.getElementById("inventory-progress-text");
    const submitBtn = document.getElementById("submit-inventory-btn");

    const API_BASE_URL = '/pos/api';
    let inventoryData = []; // Biến lưu dữ liệu gốc để lọc/xử lý

    /* ================= HÀM HỖ TRỢ (CSRF & FORMAT) ================= */
    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    const formatNum = (num) => new Intl.NumberFormat('vi-VN').format(num);

    /* ================= 1. TẢI DỮ LIỆU TỪ SERVER ================= */
    async function loadInventoryData() {
        try {
            // Gọi API lấy danh sách nguyên liệu
            const response = await fetch(`${API_BASE_URL}/kho/nguyen-lieu/`);
            if (!response.ok) throw new Error('Không thể tải dữ liệu kho.');
            
            const rawData = await response.json();

            // Chuẩn hóa dữ liệu: Thêm trường 'checked' và 'real_qty'
            inventoryData = rawData.map(item => ({
                ...item,
                // Giữ lại tên trường dữ liệu gốc của bạn
                real_qty: item.so_luong_ton, // Mặc định thực tế = tồn kho
                checked: false 
            }));

            renderTable(inventoryData);
            updateProgress();

        } catch (error) {
            console.error(error);
            tableBody.innerHTML = `
                <tr>
                    <td colspan="6" style="text-align:center; padding: 40px;">
                        <i class="bi bi-exclamation-triangle" style="font-size: 2rem; color: #ef4444;"></i>
                        <p style="margin-top:10px; color: #94a3b8;">${error.message}</p>
                    </td>
                </tr>`;
        }
    }

    /* ================= 2. RENDER BẢNG (GIAO DIỆN MỚI) ================= */
    function renderTable(data) {
        tableBody.innerHTML = ""; // Xóa spinner loading

        if (!data || data.length === 0) {
            tableBody.innerHTML = `
                <tr>
                    <td colspan="6" style="text-align:center; padding: 30px; color: #94a3b8;">
                        Không tìm thấy hàng hóa nào.
                    </td>
                </tr>`;
            return;
        }

        data.forEach((item, index) => {
            const row = document.createElement("tr");
            if (item.checked) row.classList.add("checked-item");

            // Tạo HTML cho từng dòng (Khớp với CSS mới)
            row.innerHTML = `
                <td style="text-align: center; color: #94a3b8;">${index + 1}</td>
                
                <td>
                    <div class="product-name">${item.ten_nguyen_lieu}</div>
                    <div class="product-code">ID: ${item.id}</div> 
                </td>
                
                <td style="text-align: center;">
                    <span class="unit-badge-btn">${item.don_vi_tinh}</span>
                </td>
                
                <td class="text-right" style="color: #fbbf24; font-weight: 700; font-size: 1rem;">
                    ${formatNum(item.so_luong_ton)}
                </td>
                
                <td style="text-align: center;">
                    <input type="number" 
                           class="real-qty-input" 
                           data-id="${item.id}" 
                           value="${item.real_qty}" 
                           min="0" step="any">
                </td>
                
                <td class="check-box-wrapper">
                    <input type="checkbox" 
                           class="custom-checkbox" 
                           data-id="${item.id}" 
                           ${item.checked ? "checked" : ""}>
                </td>
            `;

            tableBody.appendChild(row);
        });

        // Gắn lại sự kiện sau khi render xong
        attachEventHandlers();
    }

    /* ================= 3. XỬ LÝ SỰ KIỆN ================= */
    function attachEventHandlers() {
        // Sự kiện: Khi nhập số lượng -> Tự động check
        document.querySelectorAll(".real-qty-input").forEach(input => {
            input.addEventListener("input", (e) => {
                const id = parseInt(e.target.dataset.id);
                const val = parseFloat(e.target.value) || 0;
                
                const item = inventoryData.find(x => x.id === id);
                if (item) {
                    item.real_qty = val;
                    // Nếu nhập khác rỗng, tự động đánh dấu đã kiểm
                    if (!item.checked) {
                        item.checked = true;
                        updateRowUI(id);
                    }
                }
                updateProgress();
            });
        });

        // Sự kiện: Click checkbox thủ công
        document.querySelectorAll(".custom-checkbox").forEach(chk => {
            chk.addEventListener("change", (e) => {
                const id = parseInt(e.target.dataset.id);
                const item = inventoryData.find(x => x.id === id);
                if (item) {
                    item.checked = e.target.checked;
                    updateRowUI(id);
                }
                updateProgress();
            });
        });
    }

    // Hàm cập nhật giao diện 1 dòng (đổi màu khi check)
    function updateRowUI(id) {
        const checkbox = document.querySelector(`.custom-checkbox[data-id="${id}"]`);
        if (!checkbox) return;
        
        const row = checkbox.closest("tr");
        const item = inventoryData.find(x => x.id === id);

        checkbox.checked = item.checked;
        if (item.checked) {
            row.classList.add("checked-item");
        } else {
            row.classList.remove("checked-item");
        }
    }

    /* ================= 4. PROGRESS BAR & SEARCH ================= */
    function updateProgress() {
        const total = inventoryData.length;
        const checked = inventoryData.filter(i => i.checked).length;
        
        // Cập nhật text & thanh bar
        progressText.textContent = `${checked}/${total}`;
        const percent = total === 0 ? 0 : (checked / total) * 100;
        progressBar.style.width = `${percent}%`;

        // Chỉ cho phép gửi nếu đã kiểm kê hết (hoặc ít nhất 1 món - tùy logic của bạn)
        // Logic cũ của bạn: phải check hết mới cho gửi. Logic này: check > 0 là cho gửi.
        // Nếu muốn check hết mới cho gửi: checked === total
        submitBtn.disabled = checked === 0; 
    }

    searchInput.addEventListener("input", (e) => {
        const term = e.target.value.toLowerCase();
        // Lọc dữ liệu hiển thị
        const filtered = inventoryData.filter(item => {
            return item.ten_nguyen_lieu.toLowerCase().includes(term);
        });
        renderTable(filtered);
    });

    /* ================= 5. GỬI BÁO CÁO (SUBMIT) ================= */
    submitBtn.addEventListener("click", async () => {
        const checkedItems = inventoryData.filter(i => i.checked);
        
        if (checkedItems.length === 0) return;
        if (!confirm(`Bạn sắp gửi báo cáo cho ${checkedItems.length} mặt hàng. Tiếp tục?`)) return;

        // Chuẩn bị payload gửi lên server
        const payload = {
            items: checkedItems.map(i => ({
                nguyen_lieu_id: i.id,
                ton_thuc_te: i.real_qty
            }))
        };

        // UI Loading
        const originalContent = submitBtn.innerHTML;
        submitBtn.disabled = true;
        submitBtn.innerHTML = `<span class="spinner-border spinner-border-sm"></span> Đang gửi...`;

        try {
            const response = await fetch(`${API_BASE_URL}/kho/kiem-ke/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken')
                },
                body: JSON.stringify(payload)
            });

            const result = await response.json();

            if (response.ok) {
                alert(result.success || "Kiểm kê thành công!");
                window.location.reload(); // Load lại trang để reset
            } else {
                throw new Error(result.error || "Lỗi khi gửi báo cáo.");
            }
        } catch (error) {
            alert(`Lỗi: ${error.message}`);
            submitBtn.disabled = false;
            submitBtn.innerHTML = originalContent;
        }
    });

    // Bắt đầu chạy
    loadInventoryData();
});