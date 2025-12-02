// --- LẤY DATA TỪ HTML (body data-*) ---
const rootEl = document.body;

const machineId = parseInt(rootEl.dataset.machineId, 10);
const initialState = rootEl.dataset.initialState;

// Dữ liệu phiên từ server
const currentPhienId = rootEl.dataset.currentPhienId
    ? parseInt(rootEl.dataset.currentPhienId, 10)
    : null;

const currentCustomerName = rootEl.dataset.currentCustomerName || 'Khách Vãng Lai';
const currentStartTime = rootEl.dataset.currentStartTime || '';

// --- HELPER: getCookie ---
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

const formatCurrency = (v) => parseInt(v).toLocaleString('vi-VN') + ' VNĐ';
const formatTime = (date) =>
    date ? date.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }) : '--:--';
const formatDurationHMS = (sec) => {
    if (sec < 0) return '∞';
    const h = Math.floor(sec / 3600).toString().padStart(2, '0');
    const m = Math.floor((sec % 3600) / 60).toString().padStart(2, '0');
    const s = Math.floor(sec % 60).toString().padStart(2, '0');
    return `${h}:${m}:${s}`;
};

// --- DOM ELEMENTS ---
const lockScreen = document.getElementById('lock-screen');
const userNameEl = document.getElementById('user-name');
const startTimeEl = document.getElementById('start-time');
const durationEl = document.getElementById('duration');
const balanceEl = document.getElementById('balance');
const remainingTimeEl = document.getElementById('remaining-time-display');

// --- CHAT ELEMENTS ---
const chatToggle = document.getElementById('chat-toggle');
const chatBox = document.getElementById('chat-box');
const closeChat = document.getElementById('close-chat');
const chatInput = document.getElementById('chat-input');
const sendChatBtn = document.getElementById('send-chat');
const chatMsgs = document.getElementById('chat-messages');
const chatBadge = document.getElementById('chat-badge');

// --- STATE ---
let sessionData = {
    startTime: currentStartTime ? new Date(currentStartTime) : null,
    phienId: currentPhienId
};

let clientState = {
    remainingSeconds: -1,
    isPrepaid: false,
    lastWarningMinute: -1
};

let cart = {};
let menuItems = [];

// --- VIEW LOGIC ---
function updateLockState(isLocked) {
    if (isLocked) {
        lockScreen.style.transform = 'translateY(0)';
        document.title = 'MÁY ĐANG KHÓA';
        const form = document.getElementById('login-form-container');
        const loading = document.getElementById('login-loading');
        form && form.classList.remove('d-none');
        loading && loading.classList.add('d-none');
        const passInput = document.getElementById('login-password');
        if (passInput) passInput.value = '';
    } else {
        lockScreen.style.transform = 'translateY(-100%)';
        document.title = 'Máy Trạm - ' + currentCustomerName;
        if (sessionData.startTime) {
            startTimeEl.textContent = formatTime(sessionData.startTime);
        }
    }
}

// Nếu máy đang DANG_SU_DUNG khi load trang
if (initialState === 'DANG_SU_DUNG') {
    userNameEl.textContent = currentCustomerName;
    updateLockState(false);
}

// --- HÀM PHÁT CẢNH BÁO ---
function playWarning(message) {
    const audio = document.getElementById('warning-sound');
    if (audio) {
        audio.currentTime = 0;
        audio.play().catch((e) => console.log('Autoplay blocked:', e));
    }

    const toastHtml = `
        <div class="toast-container position-fixed top-0 start-50 translate-middle-x p-3" style="z-index: 9999">
            <div class="toast show align-items-center text-white bg-danger border-0" role="alert" aria-live="assertive" aria-atomic="true">
                <div class="d-flex">
                    <div class="toast-body fs-5 fw-bold">
                        <i class="bi bi-exclamation-triangle-fill me-2"></i> ${message}
                    </div>
                    <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
                </div>
            </div>
        </div>
    `;
    document.body.insertAdjacentHTML('beforeend', toastHtml);
    setTimeout(() => {
        const toasts = document.querySelectorAll('.toast-container');
        toasts.forEach((t) => t.remove());
    }, 5000);
}

// --- LOGIC CHAT ---
if (chatToggle && chatBox) {
    chatToggle.addEventListener('click', () => {
        chatBox.classList.remove('d-none');
        chatToggle.classList.add('d-none');
        chatBadge && chatBadge.classList.add('d-none');
        scrollToBottom();
    });
}

if (closeChat && chatBox && chatToggle) {
    closeChat.addEventListener('click', () => {
        chatBox.classList.add('d-none');
        chatToggle.classList.remove('d-none');
    });
}

function appendMessage(msg, type) {
    if (!chatMsgs) return;
    const div = document.createElement('div');
    div.className = `chat-msg ${type}`;
    div.textContent = msg;
    chatMsgs.appendChild(div);
    scrollToBottom();
}

function scrollToBottom() {
    if (!chatMsgs) return;
    chatMsgs.scrollTop = chatMsgs.scrollHeight;
}

function sendMessage() {
    const msg = chatInput.value.trim();
    if (!msg || !socket || socket.readyState !== WebSocket.OPEN) return;
    socket.send(
        JSON.stringify({
            action: 'CHAT_CLIENT_TO_SERVER',
            message: msg
        })
    );
    chatInput.value = '';
}

if (sendChatBtn && chatInput) {
    sendChatBtn.addEventListener('click', sendMessage);
    chatInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') sendMessage();
    });
}

// --- LOAD CHAT HISTORY TỪ API ---
async function loadChatHistory() {
    if (!chatMsgs) return;
    try {
        const response = await fetch(`/api/chat/history/${machineId}/`);
        if (!response.ok) return;

        const history = await response.json();

        if (history.length > 0) {
            chatMsgs.innerHTML = '';
            const sysDiv = document.createElement('div');
            sysDiv.className = 'chat-msg system';
            sysDiv.textContent = 'Chào bạn! Cần hỗ trợ gì cứ nhắn tại đây nhé.';
            chatMsgs.appendChild(sysDiv);
        }

        history.forEach((msg) => {
            const type = msg.is_tu_nhan_vien ? 'received' : 'sent';
            appendMessage(msg.noi_dung, type);
        });

        scrollToBottom();
    } catch (e) {
        console.error('Lỗi load chat history:', e);
    }
}

// --- LOGIC ĐĂNG NHẬP ---
const btnLogin = document.getElementById('btn-client-login');
const loginError = document.getElementById('login-error');

async function handleClientLogin() {
    const usernameEl = document.getElementById('login-username');
    const passwordEl = document.getElementById('login-password');
    if (!usernameEl || !passwordEl) return;

    const username = usernameEl.value.trim();
    const password = passwordEl.value.trim();

    if (!username || !password) {
        if (loginError) loginError.textContent = 'Vui lòng nhập đầy đủ thông tin.';
        return;
    }

    if (loginError) loginError.textContent = '';

    const form = document.getElementById('login-form-container');
    const loading = document.getElementById('login-loading');

    form && form.classList.add('d-none');
    loading && loading.classList.remove('d-none');

    try {
        const res = await fetch(`/pos/api/client/${machineId}/login/`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken')
            },
            body: JSON.stringify({ username, password })
        });

        const data = await res.json();
        if (!res.ok) throw new Error(data.error || 'Đăng nhập thất bại');
    } catch (e) {
        if (loginError) loginError.textContent = e.message;
        form && form.classList.remove('d-none');
        loading && loading.classList.add('d-none');
    }
}

if (btnLogin) {
    btnLogin.addEventListener('click', handleClientLogin);
    const passInput = document.getElementById('login-password');
    if (passInput) {
        passInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') handleClientLogin();
        });
    }
}

// --- LOGIC ĐĂNG XUẤT ---
const btnLogout = document.getElementById('btn-logout');
if (btnLogout) {
    btnLogout.addEventListener('click', async () => {
        if (!confirm('Bạn có chắc muốn Đăng xuất / Trả máy?')) return;
        try {
            const res = await fetch(`/pos/api/client/${machineId}/logout/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken')
                }
            });
            if (!res.ok) {
                const data = await res.json();
                throw new Error(data.error);
            }
        } catch (e) {
            alert('Lỗi đăng xuất: ' + e.message);
        }
    });
}

// --- WEBSOCKET ---
const wsProtocol = window.location.protocol === 'https:' ? 'wss://' : 'ws://';
const wsUrl = wsProtocol + window.location.host + '/ws/client/' + machineId + '/';
const socket = new WebSocket(wsUrl);

socket.onmessage = function (e) {
    const data = JSON.parse(e.data);

    // --- XỬ LÝ TRẠNG THÁI MÁY ---
    if (data.action === 'UNLOCK') {
        userNameEl.textContent = data.customer;
        sessionData.startTime = new Date();
        sessionData.phienId = data.phien_id;
        startTimeEl.textContent = formatTime(sessionData.startTime);
        updateLockState(false);
        loadMenu();

        // reset state
        clientState.remainingSeconds = -1;
        clientState.lastWarningMinute = -1;
        clientState.isPrepaid = false;
    } else if (data.action === 'LOCK') {
        updateLockState(true);
        sessionData = { startTime: null, phienId: null };
        if (data.reason) alert(data.reason);
    } else if (data.action === 'UPDATE_STATUS') {
        if (data.balance === 'N/A') {
            balanceEl.innerText = 'Trả Sau';
            balanceEl.className = 'text-success fw-bold';
            clientState.isPrepaid = false;
            clientState.remainingSeconds = -1;
        } else {
            balanceEl.innerText = formatCurrency(data.balance);
            balanceEl.className = 'text-info fw-bold';
            clientState.isPrepaid = true;
            clientState.remainingSeconds = data.remaining_seconds;
        }
    }

    // --- XỬ LÝ TIN NHẮN CHAT ---
    else if (data.action === 'NEW_CHAT_MESSAGE') {
        if (data.is_staff) {
            appendMessage(data.message, 'received');
            playWarning('Có tin nhắn mới từ nhân viên');

            if (chatBox && chatBox.classList.contains('d-none') && chatBadge) {
                chatBadge.classList.remove('d-none');
            }
        } else {
            appendMessage(data.message, 'sent');
        }
    }
};

// --- ĐỒNG HỒ CLIENT (Chạy mỗi giây) ---
setInterval(() => {
    // 1. Thời gian sử dụng (tăng dần)
    if (sessionData.startTime) {
        const diff = Math.floor((new Date() - sessionData.startTime) / 1000);
        const h = Math.floor(diff / 3600)
            .toString()
            .padStart(2, '0');
        const m = Math.floor((diff % 3600) / 60)
            .toString()
            .padStart(2, '0');
        durationEl.textContent = `${h}:${m}`;
    }

    // 2. Đếm ngược thời gian còn lại (giảm dần)
    if (clientState.isPrepaid && clientState.remainingSeconds > 0) {
        clientState.remainingSeconds--;
        remainingTimeEl.textContent = formatDurationHMS(clientState.remainingSeconds);

        if (clientState.remainingSeconds < 300) {
            remainingTimeEl.className = 'text-danger fw-bold blink';
        } else {
            remainingTimeEl.className = 'text-warning';
        }

        const minutesLeft = Math.floor(clientState.remainingSeconds / 60);
        if (minutesLeft !== clientState.lastWarningMinute) {
            if (minutesLeft === 10) {
                playWarning('Sắp hết giờ: Còn 10 phút!');
                clientState.lastWarningMinute = 10;
            } else if (minutesLeft === 5) {
                playWarning('Cảnh báo: Còn 5 phút!');
                clientState.lastWarningMinute = 5;
            } else if (minutesLeft === 1) {
                playWarning('Sắp tắt máy: Còn 1 phút! Vui lòng nạp thêm.');
                clientState.lastWarningMinute = 1;
            }
        }
    } else if (!clientState.isPrepaid) {
        remainingTimeEl.textContent = '∞';
        remainingTimeEl.className = 'text-success';
    } else if (clientState.isPrepaid && clientState.remainingSeconds <= 0) {
        remainingTimeEl.textContent = '00:00:00';
        remainingTimeEl.className = 'text-danger fw-bold';
    }
}, 1000);

// --- MENU & ORDER LOGIC ---
async function loadMenu() {
    const menuGrid = document.getElementById('menu-grid-container');
    const catSidebar = document.getElementById('category-sidebar');
    if (!menuGrid || !catSidebar) return;

    try {
        let res = await fetch('/api/menu/');
        if (res.status === 404) res = await fetch('/pos/api/menu/');
        if (!res.ok) throw new Error('Lỗi tải menu');
        menuItems = await res.json();

        const cats = new Set(menuItems.map((i) => i.danh_muc));
        let html = `<button class="cat-btn active" onclick="filterMenu('all', this)"><i class="bi bi-grid-fill"></i> Tất Cả</button>`;
        cats.forEach((cat) => {
            html += `<button class="cat-btn" onclick="filterMenu('${cat}', this)"><i class="bi bi-tag-fill"></i> ${cat}</button>`;
        });
        catSidebar.innerHTML = html;
        renderMenu(menuItems);
    } catch (e) {
        menuGrid.innerHTML = '<p class="text-danger text-center pt-5">Lỗi kết nối menu.</p>';
    }
}

window.filterMenu = function (cat, btn) {
    document.querySelectorAll('.cat-btn').forEach((b) => b.classList.remove('active'));
    if (btn) btn.classList.add('active');
    const filtered = cat === 'all' ? menuItems : menuItems.filter((i) => i.danh_muc === cat);
    renderMenu(filtered);
};

function renderMenu(items) {
    const menuGrid = document.getElementById('menu-grid-container');
    if (!menuGrid) return;

    menuGrid.innerHTML = '';
    items.forEach((item) => {
        const img = item.hinh_anh || 'https://placehold.co/300x200/1e293b/FFFFFF?text=Món+Ngon';
        menuGrid.innerHTML += `
            <div class="menu-item" onclick="addToCart(${item.id})">
                <img src="${img}" class="menu-img" loading="lazy">
                <div class="menu-info">
                    <div class="menu-name" title="${item.ten_mon}">${item.ten_mon}</div>
                    <div class="menu-price">${formatCurrency(item.don_gia)}</div>
                </div>
            </div>
        `;
    });
}

window.addToCart = function (id) {
    if (!cart[id]) {
        const item = menuItems.find((i) => i.id === id);
        if (!item) return;
        cart[id] = { ...item, qty: 1 };
    } else {
        cart[id].qty++;
    }
    updateCartUI();
};

window.changeQty = function (id, delta) {
    if (cart[id]) {
        cart[id].qty += delta;
        if (cart[id].qty <= 0) delete cart[id];
        updateCartUI();
    }
};

function updateCartUI() {
    const currentCartEl = document.getElementById('current-cart');
    if (!currentCartEl) return;

    currentCartEl.innerHTML = '';
    let total = 0;

    Object.values(cart).forEach((item) => {
        total += item.don_gia * item.qty;
        currentCartEl.innerHTML += `
            <div class="cart-item">
                <div style="flex:1">
                    <div class="fw-bold text-white">${item.ten_mon}</div>
                    <div class="text-warning small">${formatCurrency(item.don_gia)}</div>
                </div>
                <div class="d-flex align-items-center gap-2">
                    <button class="qty-btn" onclick="changeQty(${item.id}, -1)">-</button>
                    <span class="fw-bold text-white" style="width:20px; text-align:center">${item.qty}</span>
                    <button class="qty-btn" onclick="changeQty(${item.id}, 1)">+</button>
                </div>
            </div>
        `;
    });

    const totalEl = document.getElementById('cart-total');
    const countEl = document.getElementById('cart-count');
    if (totalEl) totalEl.textContent = formatCurrency(total);
    if (countEl) countEl.textContent = Object.keys(cart).length;
}

// Gửi order
const sendOrderBtn = document.getElementById('btn-send-order');
if (sendOrderBtn) {
    sendOrderBtn.addEventListener('click', async function () {
        if (Object.keys(cart).length === 0) return alert('Giỏ hàng trống!');
        if (!sessionData.phienId) return alert('Lỗi phiên! Vui lòng tải lại trang.');

        const btn = this;
        btn.disabled = true;
        btn.innerHTML = 'Đang gửi...';

        try {
            const res = await fetch('/api/order/tao-moi/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken')
                },
                body: JSON.stringify({
                    items: Object.values(cart).map((i) => ({ id: i.id, so_luong: i.qty })),
                    loai_don_hang: 'GHI_NO',
                    phien_id: sessionData.phienId
                })
            });

            const data = await res.json();
            if (!res.ok) throw new Error(data.error);

            alert('✅ Đã gửi yêu cầu thành công!');
            cart = {};
            updateCartUI();

            const modalEl = document.getElementById('orderModal');
            if (modalEl && window.bootstrap) {
                const modal = window.bootstrap.Modal.getInstance(modalEl);
                modal && modal.hide();
            }
        } catch (e) {
            alert('❌ ' + e.message);
        } finally {
            btn.disabled = false;
            btn.innerHTML = '<i class="bi bi-send-fill me-2"></i> Gửi Yêu Cầu';
        }
    });
}

// Auto load menu khi mở modal
const orderModalEl = document.getElementById('orderModal');
if (orderModalEl) {
    orderModalEl.addEventListener('show.bs.modal', () => {
        if (menuItems.length === 0) loadMenu();
    });
}

// Load lịch sử chat khi mở trang
loadChatHistory();
