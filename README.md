# 🎮 QUẢN NET PRO – CYBER GAMING MANAGEMENT SYSTEM
> Elite Gaming Arena Management Platform  
> 🔥 Realtime – Hiện đại – Chuẩn phòng net/cyber game

---

## 📌 GIỚI THIỆU DỰ ÁN
**Quản Net Pro** là hệ thống quản lý phòng net / cyber game được xây dựng nhằm:
- Tự động hóa việc quản lý máy, khách hàng, ca làm việc
- Theo dõi trạng thái máy theo **thời gian thực**
- Quản lý doanh thu, dịch vụ, kho hàng một cách trực quan
- Hỗ trợ mô hình **phòng net hiện đại – chuyên nghiệp**

Dự án hướng tới việc thay thế cách quản lý thủ công bằng một hệ thống **Realtime – Chính xác – Dễ sử dụng** với giao diện đậm chất gaming.

---

## 🧠 CÔNG NGHỆ SỬ DỤNG
- **Backend:** Django, Django REST Framework
- **Realtime:** Django Channels, Redis
- **Database:** MySQL
- **Frontend:** HTML, CSS (Neon/Dark UI), JavaScript
- **Scheduler:** APScheduler (tác vụ tự động)
- **Admin UI:** Jazzmin
- **Khác:** Pillow, PyMySQL

---

## 👥 PHÂN QUYỀN & CHỨC NĂNG HỆ THỐNG

### 👤 KHÁCH HÀNG
Khách hàng sử dụng máy tại phòng net:
- Đăng nhập tài khoản cá nhân
- Xem thời gian sử dụng và thời gian còn lại
- Xem số dư tài khoản
- Gọi món dịch vụ (nước uống, đồ ăn)
- Xem trạng thái phiên sử dụng

📷 **Giao diện màn hình khách hàng**
![Client Screen](docs/images/client_screen.png)

---

### 🧑‍💼 NHÂN VIÊN
Nhân viên trực ca, vận hành phòng máy:
- Mở / kết thúc ca làm việc
- Tạo và quản lý khách hàng
- Nạp tiền cho khách
- Bán dịch vụ (POS bán lẻ)
- Theo dõi trạng thái máy đang hoạt động

📷 **Giao diện nhân viên**
![Staff Dashboard](docs/images/staff_dashboard.png)

---

### 🛠️ QUẢN TRỊ VIÊN (ADMIN)
Quản lý toàn bộ hệ thống:
- Quản lý máy, khu vực, danh mục
- Quản lý dịch vụ, menu, kho hàng
- Thống kê doanh thu theo ngày / tuần
- Quản lý nhân viên & phân quyền
- Theo dõi cảnh báo tồn kho

📷 **Giao diện quản trị viên**
![Admin Dashboard](docs/images/admin_dashboard.png)

---

## 📊 TÍNH NĂNG NỔI BẬT
- 🔴 Realtime trạng thái máy (Channels + Redis)
- 💰 Thống kê doanh thu trực quan
- ⏱️ Quản lý ca làm việc
- 🛒 POS bán lẻ & gọi món
- 📦 Cảnh báo tồn kho thấp
- 🔔 Scheduler tự động (đóng phiên, xử lý ca)

---

## ⚙️ CÀI ĐẶT & CHẠY DỰ ÁN

### 1️⃣ Clone project
```bash
git clone https://github.com/oanha3101/Python_NET
2️⃣ Tạo môi trường ảo
python -m venv venv
venv\Scripts\activate

3️⃣ Cài thư viện
pip install -r requirements.txt
4️⃣ Cấu hình Database & Redis

MySQL

Redis (Docker hoặc local)

docker run -p 6379:6379 redis
5️⃣ Chạy hệ thống
python manage.py migrate
python manage.py runserver
📁 CẤU TRÚC THƯ MỤC
Python_NET/
├── accounts/
├── dashboard/
├── quanly/
├── templates/
├── static/
├── docs/
│   └── images/
├── manage.py
├── requirements.txt
└── README.md
🚀 HƯỚNG PHÁT TRIỂN

Ứng dụng mobile cho khách hàng

Thống kê nâng cao & biểu đồ realtime

AI dự đoán giờ cao điểm

Tích hợp thanh toán QR / ví điện tử