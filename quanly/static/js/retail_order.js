document.addEventListener('DOMContentLoaded', function() {
    const categoryList = document.getElementById('category-list');
    const menuGrid = document.getElementById('menu-grid');
    const searchBar = document.getElementById('search-bar');
    const cartContainer = document.getElementById('cart-container');
    const cartTotalEl = document.getElementById('cart-total');
    const checkoutBtn = document.getElementById('checkout-btn');
    let menuData = [];
    let cart = {};

    function renderCategories(categories) {
        categoryList.innerHTML = `<a href="#" class="list-group-item list-group-item-action active" data-category="all">Tất Cả Danh Mục</a>`;
        categories.forEach(cat => categoryList.innerHTML += `<a href="#" class="list-group-item list-group-item-action" data-category="${cat}">${cat}</a>`);
    }

    function renderMenu(items) {
        menuGrid.innerHTML = '';
        if (items.length === 0) { menuGrid.innerHTML = '<p class="text-muted text-center col-12">Không có sản phẩm.</p>'; return; }
        items.forEach(item => {
            menuGrid.innerHTML += `
                <div class="card menu-item" data-item-id="${item.id}">
                    <div class="card-body p-2">
                        <h6 class="card-title small mb-1">${item.ten_mon}</h6>
                        <p class="card-text small text-danger fw-bold">${formatCurrency(item.don_gia)}</p>
                    </div>
                </div>`;
        });
    }

    function renderCart() {
        cartContainer.innerHTML = '';
        let total = 0;
        const items = Object.values(cart);
        document.getElementById('empty-cart-message').style.display = items.length === 0 ? 'block' : 'none';
        items.forEach(item => {
            const itemTotal = parseFloat(item.data.don_gia) * item.so_luong;
            total += itemTotal;
            cartContainer.innerHTML += `
                <div class="list-group-item">
                    <div class="d-flex w-100 justify-content-between"><h6 class="mb-1 small">${item.data.ten_mon}</h6><small class="fw-bold">${formatCurrency(itemTotal)}</small></div>
                    <div class="d-flex align-items-center justify-content-between mt-1">
                        <small class="text-muted">${formatCurrency(item.data.don_gia)}</small>
                        <div class="input-group input-group-sm w-auto">
                            <button class="btn btn-outline-secondary cart-item-controls" data-item-id="${item.data.id}" data-action="decrease">-</button>
                            <input type="text" class="form-control text-center" value="${item.so_luong}" readonly style="width: 40px;">
                            <button class="btn btn-outline-secondary cart-item-controls" data-item-id="${item.data.id}" data-action="increase">+</button>
                        </div>
                    </div>
                </div>`;
        });
        cartTotalEl.textContent = formatCurrency(total);
    }

    function updateCart(itemId, action) {
        itemId = parseInt(itemId);
        if (action === 'increase') cart[itemId].so_luong++;
        else if (action === 'decrease') { if (cart[itemId].so_luong > 1) cart[itemId].so_luong--; else delete cart[itemId]; }
        renderCart();
    }

    function addToCart(itemId) {
        itemId = parseInt(itemId);
        if (cart[itemId]) cart[itemId].so_luong++;
        else { const itemData = menuData.find(item => item.id === itemId); if (itemData) cart[itemId] = { data: itemData, so_luong: 1 }; }
        renderCart();
    }

    async function checkout() {
        const items = Object.values(cart).map(item => ({ id: item.data.id, so_luong: item.so_luong }));
        if (items.length === 0) return alert('Giỏ hàng trống!');
        checkoutBtn.disabled = true;
        try {
            await postData('/order/tao-moi/', { items, loai_don_hang: 'BAN_LE', phien_id: null });
            alert('Thanh toán thành công!'); cart = {}; renderCart();
            if(window.opener) window.opener.postMessage('order_successful', '*');
        } catch (error) { alert(error.message); }
        finally { checkoutBtn.disabled = false; }
    }

    async function initialize() {
        try {
            menuData = await fetchData('/menu/');
            renderCategories([...new Set(menuData.map(item => item.danh_muc))]);
            renderMenu(menuData);
        } catch (error) { alert(error.message); }
    }

    categoryList.addEventListener('click', (e) => {
        e.preventDefault(); const link = e.target.closest('a'); if (!link) return;
        categoryList.querySelectorAll('a').forEach(a => a.classList.remove('active')); link.classList.add('active');
        const cat = link.dataset.category; searchBar.value = '';
        renderMenu(cat === 'all' ? menuData : menuData.filter(item => item.danh_muc === cat));
    });

    searchBar.addEventListener('input', (e) => {
        const term = e.target.value.toLowerCase();
        const activeCat = categoryList.querySelector('a.active').dataset.category;
        const list = activeCat === 'all' ? menuData : menuData.filter(i => i.danh_muc === activeCat);
        renderMenu(list.filter(i => i.ten_mon.toLowerCase().includes(term)));
    });

    menuGrid.addEventListener('click', e => { const c = e.target.closest('.menu-item'); if(c) addToCart(c.dataset.itemId); });
    cartContainer.addEventListener('click', e => { const b = e.target.closest('.cart-item-controls'); if(b) updateCart(b.dataset.itemId, b.dataset.action); });
    checkoutBtn.addEventListener('click', checkout);
    initialize();
});