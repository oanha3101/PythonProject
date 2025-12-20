document.addEventListener('DOMContentLoaded', function() {
    const menuContainer = document.getElementById('menu-container');
    const cartContainer = document.getElementById('cart-container');
    const promoCodeInput = document.getElementById('promo-code-input');
    const applyPromoBtn = document.getElementById('apply-promo-btn');
    const promoMessageEl = document.getElementById('promo-message');
    
    let menuData = [];
    let cart = {}; 
    let appliedPromotion = null;
    
    const urlParams = new URLSearchParams(window.location.search);
    const sessionId = urlParams.get('phien_id');
    const machineName = urlParams.get('may_ten');

    if (sessionId && machineName) {
        document.getElementById('page-title').innerHTML = `Order cho <span class="text-primary fw-bold">${machineName}</span>`;
        document.getElementById('checkout-cash-btn').style.display = 'none';
        document.getElementById('checkout-debt-btn').innerHTML = '<i class="bi bi-receipt me-1"></i> Ghi Nợ / Order';
    } else {
        document.getElementById('checkout-debt-btn').style.display = 'none';
    }

    function renderCart() {
        cartContainer.innerHTML = '';
        let subtotal = 0;
        const items = Object.values(cart);
        document.getElementById('empty-cart-message').style.display = items.length === 0 ? 'block' : 'none';
        items.forEach(item => {
            const total = item.data.don_gia * item.so_luong;
            subtotal += total;
            cartContainer.innerHTML += `
                <div class="list-group-item">
                    <div class="d-flex w-100 justify-content-between"><h6 class="mb-1">${item.data.ten_mon}</h6><small class="fw-bold">${formatCurrency(total)}</small></div>
                    <div class="d-flex align-items-center justify-content-between mt-1">
                        <small class="text-muted">${formatCurrency(item.data.don_gia)}</small>
                        <div class="input-group input-group-sm w-auto">
                            <button class="btn btn-outline-secondary cart-item-controls" data-item-id="${item.data.id}" data-action="decrease">-</button>
                            <input type="text" class="form-control text-center" value="${item.so_luong}" style="width: 40px;" readonly>
                            <button class="btn btn-outline-secondary cart-item-controls" data-item-id="${item.data.id}" data-action="increase">+</button>
                        </div>
                    </div>
                </div>`;
        });

        document.getElementById('cart-subtotal').textContent = formatCurrency(subtotal);
        let discount = appliedPromotion ? appliedPromotion.applied_discount_amount : 0;
        let final = appliedPromotion ? appliedPromotion.total_after_discount : subtotal;
        
        if(appliedPromotion) {
             promoMessageEl.textContent = appliedPromotion.message;
             promoMessageEl.className = 'form-text d-block mt-1 text-success';
        } else {
             promoMessageEl.textContent = '';
        }

        document.getElementById('cart-discount').textContent = `- ${formatCurrency(discount)}`;
        document.getElementById('cart-total').textContent = formatCurrency(final);
    }

    function updateCart(id, action) {
        id = parseInt(id);
        if (action === 'increase') cart[id].so_luong++;
        else if (action === 'decrease') { if (cart[id].so_luong > 1) cart[id].so_luong--; else delete cart[id]; }
        appliedPromotion = null; renderCart();
    }

    function addToCart(id) {
        id = parseInt(id);
        if (cart[id]) cart[id].so_luong++;
        else { const i = menuData.find(x => x.id === id); if (i) cart[id] = { data: i, so_luong: 1 }; }
        appliedPromotion = null; renderCart();
    }

    async function loadMenu() {
        try {
            menuData = await fetchData('/menu/');
            const grouped = menuData.reduce((acc, item) => { (acc[item.danh_muc] = acc[item.danh_muc] || []).push(item); return acc; }, {});
            menuContainer.innerHTML = '';
            for (const cat in grouped) {
                let html = `<h5 class="mt-3 text-secondary">${cat}</h5><div class="menu-grid">`;
                grouped[cat].forEach(item => {
                    html += `<div class="card menu-item" data-item-id="${item.id}"><div class="card-body p-2 text-center"><h6 class="card-title small mb-1">${item.ten_mon}</h6><p class="card-text small text-danger fw-bold">${formatCurrency(item.don_gia)}</p></div></div>`;
                });
                menuContainer.innerHTML += html + '</div>';
            }
        } catch (e) { menuContainer.innerHTML = '<div class="alert alert-danger">Lỗi menu.</div>'; }
    }

    async function checkPromotion() {
        const code = promoCodeInput.value.trim();
        if (!code || Object.keys(cart).length === 0) return;
        const items = Object.values(cart).map(i => ({ id: i.data.id, so_luong: i.so_luong }));
        try {
            const res = await postData('/promotions/check/', { ma_khuyen_mai: code, items });
            appliedPromotion = { ...res, message: res.success };
            renderCart();
        } catch (e) { promoMessageEl.textContent = e.message; promoMessageEl.className = 'text-danger'; appliedPromotion = null; renderCart(); }
    }

    async function checkout(type, btn) {
        const items = Object.values(cart).map(i => ({ id: i.data.id, so_luong: i.so_luong }));
        if (items.length === 0) return alert('Giỏ hàng trống');
        btn.disabled = true;
        const finalType = sessionId ? 'GHI_NO' : type;
        const payload = { items, loai_don_hang: finalType, phien_id: sessionId };
        if (appliedPromotion) payload.ma_khuyen_mai = appliedPromotion.ma_khuyen_mai;
        
        try {
            const res = await postData('/order/tao-moi/', payload);
            alert(finalType === 'GHI_NO' ? `Ghi nợ thành công: ${formatCurrency(res.tong_tien_cuoi)}` : `Thanh toán thành công: ${formatCurrency(res.tong_tien_cuoi)}`);
            if (window.opener) window.opener.postMessage('order_successful', '*');
            window.close();
        } catch (e) { alert(e.message); btn.disabled = false; }
    }

    menuContainer.addEventListener('click', e => { const c = e.target.closest('.menu-item'); if(c) addToCart(c.dataset.itemId); });
    cartContainer.addEventListener('click', e => { const b = e.target.closest('.cart-item-controls'); if(b) updateCart(b.dataset.itemId, b.dataset.action); });
    applyPromoBtn.addEventListener('click', checkPromotion);
    document.getElementById('checkout-cash-btn').addEventListener('click', (e) => checkout('BAN_LE', e.currentTarget));
    document.getElementById('checkout-debt-btn').addEventListener('click', (e) => checkout('GHI_NO', e.currentTarget));
    loadMenu(); renderCart();
});