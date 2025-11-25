/**
 * Customer Management Page JavaScript - Fixed ID Undefined Error
 */

document.addEventListener('DOMContentLoaded', function () {
  // ===== DOM ELEMENTS =====
  const customerTableBody = document.getElementById('customer-table-body');
  const searchInput = document.getElementById('customer-search-input');
  const statusFilter = document.getElementById('status-filter');
  const sortSelect = document.getElementById('sort-select');
  const customerCountText = document.getElementById('customer-count-text');

  const detailPlaceholder = document.getElementById('detail-placeholder');
  const detailView = document.getElementById('detail-view');

  // Buttons & Modals
  const addCustomerBtn = document.getElementById('add-customer-btn');
  const depositBtn = document.getElementById('deposit-btn');
  const changePasswordBtn = document.getElementById('change-password-btn');
  const deleteCustomerBtn = document.getElementById('delete-customer-btn');

  const bootstrap = window.bootstrap;
  const addCustomerModal = new bootstrap.Modal(document.getElementById('addCustomerModal'));
  const depositModal = new bootstrap.Modal(document.getElementById('depositModal'));
  const changePasswordModal = new bootstrap.Modal(document.getElementById('changePasswordModal'));

  const addCustomerForm = document.getElementById('addCustomerForm');
  const depositForm = document.getElementById('depositForm');
  const changePasswordForm = document.getElementById('changePasswordForm');

  // ===== STATE =====
  let customers = [];
  let selectedCustomerId = null;
  const API_BASE_URL = '/pos/api';

  // ===== UTILITY FUNCTIONS =====
  const formatCurrency = (value) => Math.ceil(value || 0).toLocaleString('vi-VN') + ' đ';

  function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
      const cookies = document.cookie.split(';');
      for (let i = 0; i < cookies.length; i++) {
        const cookie = cookies[i].trim();
        if (cookie.substring(0, name.length + 1) === name + '=') {
          cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
          break;
        }
      }
    }
    return cookieValue;
  }

  const apiRequest = async (url, options = {}) => {
    try {
      options.headers = {
        'Content-Type': 'application/json',
        'X-CSRFToken': getCookie('csrftoken'),
        ...options.headers,
      };
      const response = await fetch(`${API_BASE_URL}${url}`, options);
      if (response.status === 204) return null;
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || JSON.stringify(result));
      return result;
    } catch (error) {
      throw error;
    }
  };

  // ===== TABLE RENDER (ĐÃ CẬP NHẬT CĂN GIỮA & TRẠNG THÁI) =====
  function renderCustomerTable(data) {
    customerTableBody.innerHTML = '';

    if (!data || data.length === 0) {
      customerTableBody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding:24px; font-size:13px; color:#94a3b8;">Không tìm thấy khách hàng nào.</td></tr>`;
      return;
    }

    const rowsHtml = data.map(customer => {
      const customerId = customer.tai_khoan_id || customer.id;
      const isSelected = selectedCustomerId && (customerId == selectedCustomerId);
      const activeClass = isSelected ? 'selected' : '';
      
      const name = customer.username || 'Không tên';
      const firstChar = name.trim().charAt(0).toUpperCase() || '?';
      const revenue = customer.tong_doanh_thu || 0; 
      const balance = customer.so_du || 0;
      const lastSeen = customer.lan_cuoi || 'Chưa truy cập';

      // --- LOGIC TRẠNG THÁI MỚI ---
      let statusHtml = '';
      
      if (customer.is_active === false) {
          // Bị khóa
          statusHtml = `<span class="status-pill" style="background:rgba(239,68,68,0.1); color:#ef4444; border:1px solid rgba(239,68,68,0.2);">Đã khóa</span>`;
      } else if (customer.is_online) {
          // Đang ngồi máy (Dựa vào biến is_online từ View)
          statusHtml = `<span class="status-pill" style="background:rgba(16,185,129,0.2); color:#10b981; border:1px solid rgba(16,185,129,0.3);"><i class="bi bi-circle-fill" style="font-size:8px; margin-right:4px;"></i>Đang chơi</span>`;
      } else {
          // Tài khoản bình thường nhưng không ngồi máy
          statusHtml = `<span class="status-pill" style="background:rgba(148,163,184,0.1); color:#94a3b8; border:1px solid rgba(148,163,184,0.2);">Offline</span>`;
      }

      // Lưu ý: Đã bỏ class "text-right" vì CSS đã căn giữa toàn bộ
      return `
        <tr class="${activeClass}" data-id="${customerId}">
          <td>
            <div class="customer-name-cell">
              <div class="customer-avatar">${firstChar}</div>
              <div style="text-align: left;"> <div class="customer-name-main">${name}</div>
                <div class="customer-name-sub">ID: ${customerId}</div>
              </div>
            </div>
          </td>
          
          <td style="color: var(--text-muted);">${formatCurrency(revenue)}</td>
          
          <td style="font-weight: 600; color: #10b981;">
            ${formatCurrency(balance)}
          </td>

          <td>${lastSeen}</td>
          <td>${statusHtml}</td>
          <td>
            <button class="table-detail-btn" type="button" data-id="${customerId}">
                Chi tiết
            </button>
          </td>
        </tr>
      `;
    }).join('');

    customerTableBody.innerHTML = rowsHtml;
  }
  
  // ===== SỰ KIỆN CLICK BẢNG (EVENT DELEGATION) =====
  customerTableBody.addEventListener('click', function(e) {
    const target = e.target;
    
    // 1. Kiểm tra xem có bấm vào nút "Chi tiết" không
    const detailBtn = target.closest('.table-detail-btn');
    if (detailBtn) {
        const id = detailBtn.dataset.id;
        // Chặn nếu ID là undefined (chuỗi "undefined")
        if (!id || id === "undefined") return;
        
        console.log("Bấm nút Chi tiết ID:", id);
        handleSelectCustomer(id);
        e.stopPropagation(); 
        return;
    }

    // 2. Kiểm tra xem có bấm vào dòng (TR) không
    const row = target.closest('tr');
    if (row) {
        const id = row.dataset.id;
        if (!id || id === "undefined") return; 
        handleSelectCustomer(id);
    }
  });

  // Hàm xử lý chung khi chọn khách
  function handleSelectCustomer(id) {
    selectedCustomerId = id; 

    // 1. Highlight dòng
    const rows = customerTableBody.querySelectorAll('tr');
    rows.forEach(r => {
        if (r.dataset.id == id) r.classList.add('selected');
        else r.classList.remove('selected');
    });

    // 2. Hiển thị chi tiết
    renderDetailView();
  }

  function renderDetailView() {
    if (!selectedCustomerId) {
      detailPlaceholder.classList.remove('hidden');
      detailView.classList.add('hidden');
      return;
    }

    // Tìm khách hàng (so sánh lỏng lẻo == vì id có thể là string hoặc number)
    // Cập nhật logic tìm kiếm ID
    const customer = customers.find((c) => (c.tai_khoan_id || c.id) == selectedCustomerId);
    
    if (!customer) {
        console.warn("Không tìm thấy dữ liệu khách hàng ID:", selectedCustomerId);
        return;
    }

    document.getElementById('detail-username').textContent = customer.username || 'Không tên';
    document.getElementById('detail-balance').textContent = formatCurrency(customer.so_du);

    detailPlaceholder.classList.add('hidden');
    detailView.classList.remove('hidden');
  }

  // ===== FILTER + SORT =====
  function applyFiltersAndRender() {
    const term = (searchInput.value || '').trim().toLowerCase();
    const status = statusFilter.value;
    const sortBy = sortSelect.value;

    let filtered = customers.filter((c) => {
      // Cập nhật logic filter ID
      const cid = c.tai_khoan_id || c.id || '';
      const haystack = [c.username, c.email, c.phone, cid].map(val => String(val || '').toLowerCase()).join(' ');
      if (term && !haystack.includes(term)) return false;
      
      const isLocked = c.is_active === false; // Bị khóa nếu is_active là false
      const isOnline = !!c.is_online;         // Đang chơi
      
      // Xử lý lọc theo value từ HTML
      if (status === 'online') {
          // Chọn 'Đang chơi' -> Phải online và không bị khóa
          if (!isOnline || isLocked) return false;
      } 
      else if (status === 'offline') {
          // Chọn 'Offline' -> Không online và không bị khóa
          if (isOnline || isLocked) return false;
      } 
      else if (status === 'locked') {
          // Chọn 'Đã khóa' -> Phải bị khóa
          if (!isLocked) return false;
      }
      // Nếu status === 'all' thì return true (lấy hết)

      return true;
    });

    filtered.sort((a, b) => {
      const revA = a.tong_doanh_thu || 0;
      const revB = b.tong_doanh_thu || 0;
      const balA = a.so_du || 0;
      const balB = b.so_du || 0;

      switch (sortBy) {
        case 'name': return (a.username || '').localeCompare(b.username || '');
        case 'balance_desc': return balB - balA;
        case 'balance_asc': return balA - balB;
        case 'revenue_desc': return revB - revA;
        case 'revenue_asc': return revA - revB;
        default: return 0;
      }
    });

    customerCountText.textContent = `Tìm thấy ${filtered.length} khách hàng`;
    renderCustomerTable(filtered);
  }

  // ===== LOAD DATA =====
  function loadInitialData() {
    const scriptTag = document.getElementById('customer-json-data');
    if (scriptTag && scriptTag.textContent) {
      try {
        customers = JSON.parse(scriptTag.textContent);
        // Chuẩn hóa ID ngay khi load
        customers = customers.map(c => ({
            ...c,
            // Ưu tiên tai_khoan_id, nếu không có thì dùng id
            tai_khoan_id: c.tai_khoan_id || c.id
        }));
        applyFiltersAndRender();
        return true;
      } catch (e) {
        console.error("Lỗi JSON:", e);
        return false;
      }
    }
    return false;
  }

  async function fetchCustomersFromApi() {
    customerTableBody.innerHTML = `<tr><td colspan="5"><div class="loading-spinner"><div class="spinner"></div></div></td></tr>`;
    try {
      const rawData = await apiRequest('/khach-hang/');
      customers = rawData.map(c => ({
        ...c,
        // Map cả 2 trường để chắc chắn có ID
        tai_khoan_id: c.tai_khoan_id || c.id, 
        id: c.id || c.tai_khoan_id,
        tong_doanh_thu: c.tong_doanh_thu || c.total_spent || 0, 
      }));
      applyFiltersAndRender();
      if (selectedCustomerId) renderDetailView();
    } catch (error) {
      customerTableBody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:#ef4444;">Lỗi tải: ${error.message}</td></tr>`;
    }
  }

  function initCustomerPage() {
      if (!loadInitialData()) {
          fetchCustomersFromApi();
      }
  }

  // ===== EVENT LISTENERS =====
  addCustomerBtn.addEventListener('click', () => {
    addCustomerForm.reset();
    document.getElementById('add-customer-error')?.classList.add('d-none');
    addCustomerModal.show();
  });
  
  // Sửa logic tìm ID trong các nút hành động
  const findCustomerById = (id) => customers.find(c => (c.tai_khoan_id || c.id) == id);

  depositBtn.addEventListener('click', () => {
    const customer = findCustomerById(selectedCustomerId);
    if (!customer) return;
    document.getElementById('deposit-customer-name').textContent = customer.username;
    depositForm.reset();
    depositModal.show();
  });

  changePasswordBtn.addEventListener('click', () => {
    const customer = findCustomerById(selectedCustomerId);
    if (!customer) return;
    document.getElementById('change-password-customer-name').textContent = customer.username;
    changePasswordForm.reset();
    changePasswordModal.show();
  });

  deleteCustomerBtn.addEventListener('click', async () => {
    if (!selectedCustomerId || !confirm(`Xóa vĩnh viễn khách hàng này?`)) return;
    try {
      await apiRequest(`/khach-hang/${selectedCustomerId}/`, { method: 'DELETE' });
      alert('Đã xóa thành công.');
      selectedCustomerId = null;
      renderDetailView(); 
      await fetchCustomersFromApi(); 
    } catch (error) {
      alert(`Lỗi xóa: ${error.message}`);
    }
  });

  searchInput.addEventListener('input', applyFiltersAndRender);
  statusFilter.addEventListener('change', applyFiltersAndRender);
  sortSelect.addEventListener('change', applyFiltersAndRender);

  addCustomerForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await apiRequest('/khach-hang/', {
        method: 'POST',
        body: JSON.stringify({
          username: document.getElementById('new-username').value,
          password: document.getElementById('new-password').value,
        }),
      });
      addCustomerModal.hide();
      await fetchCustomersFromApi(); 
    } catch (err) {
      const errEl = document.getElementById('add-customer-error');
      if(errEl) { errEl.textContent = err.message; errEl.classList.remove('d-none'); }
    }
  });

  depositForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await apiRequest(`/khach-hang/${selectedCustomerId}/nap-tien/`, {
        method: 'POST',
        body: JSON.stringify({ so_tien: document.getElementById('deposit-amount').value }),
      });
      depositModal.hide();
      await fetchCustomersFromApi(); 
    } catch (err) { alert(err.message); }
  });

  changePasswordForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await apiRequest(`/khach-hang/${selectedCustomerId}/`, {
        method: 'PATCH',
        body: JSON.stringify({ new_password: document.getElementById('change-password-new').value }),
      });
      changePasswordModal.hide();
      alert('Đổi mật khẩu thành công');
    } catch (err) { alert(err.message); }
  });

  initCustomerPage();
});