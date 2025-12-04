# quanly/views.py (MERGED & CLEANED)

from decimal import Decimal
from datetime import datetime, time, timedelta
import math

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.urls import reverse_lazy
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.timezone import make_aware
from django.db.models import (
    Sum, Max, Q, F, Value, DecimalField, Exists, OuterRef
)
from django.db.models.functions import Coalesce

from .models import NhanVien, May, PhienSuDung, KhachHang, GiaoDichTaiChinh

# Lấy custom user model (TaiKhoan)
TaiKhoan = get_user_model()


# <<< DECORATOR CHUYÊN BIỆT ĐỂ CHẶN ADMIN KHỎI POS >>>
def cashier_access_required(view_func):
    """
    Decorator: Đảm bảo người dùng là Nhân viên (KHÔNG phải Admin), 
    nếu là Admin thì chuyển hướng về Dashboard.
    """
    def wrapper(request, *args, **kwargs):
        user = request.user

        # 1. Nếu chưa đăng nhập, Django tự xử lý (login_required sẽ redirect)
        if not user.is_authenticated:
            return view_func(request, *args, **kwargs)

        # 2. CHẶN ADMIN
        if user.is_staff and user.loai_tai_khoan == TaiKhoan.LoaiTaiKhoan.ADMIN:
            return redirect(reverse_lazy('dashboard_home'))

        # 3. Cho phép tiếp tục nếu là Nhân viên
        return view_func(request, *args, **kwargs)

    return login_required(wrapper)


# -----------------------------------------------------------
# CÁC VIEW CỦA ỨNG DỤNG QUANLY (POS)
# -----------------------------------------------------------

@cashier_access_required
def pos_view(request):
    """View tổng quan máy (POS)."""

    today = timezone.localdate()

    # 1. Thống kê máy
    total_machines = May.objects.count()

    active_sessions_qs = PhienSuDung.objects.filter(
        trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA
    )

    active_machines = active_sessions_qs.values("may").distinct().count()
    usage_rate = round((active_machines / total_machines) * 100, 1) if total_machines else 0

    # 2. Doanh thu hôm nay (dùng khoảng thời gian aware)
    start = make_aware(datetime.combine(today, time.min))
    end = make_aware(datetime.combine(today, time.max))

    revenue_qs = GiaoDichTaiChinh.objects.filter(
        thoi_gian_giao_dich__range=(start, end)
    )
    today_revenue = revenue_qs.aggregate(total=Sum("so_tien"))["total"] or 0

    # 3. Khách đang online
    online_customers_count = active_sessions_qs.filter(
        khach_hang__isnull=False
    ).values("khach_hang").distinct().count()

    # 4. Doanh thu theo ngày trong tuần hiện tại
    labels = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
    start_of_week = today - timedelta(days=today.weekday())  # Thứ 2

    daily_revenue = []
    for i in range(7):
        day = start_of_week + timedelta(days=i)
        day_start = make_aware(datetime.combine(day, time.min))
        day_end = make_aware(datetime.combine(day, time.max))
        total = GiaoDichTaiChinh.objects.filter(
            thoi_gian_giao_dich__range=(day_start, day_end)
        ).aggregate(total=Sum("so_tien"))["total"] or 0

        daily_revenue.append({"label": labels[i], "value": float(total)})

    max_value = max((d["value"] for d in daily_revenue), default=0)
    for d in daily_revenue:
        d["percent"] = int(d["value"] / max_value * 100) if max_value else 0

    # 5. Donut chart: trạng thái máy
    radius = 80
    circumference = 2 * 3.1416 * radius
    used_length = circumference * usage_rate / 100
    free_length = circumference - used_length
    donut_dasharray = f"{used_length:.0f} {free_length:.0f}"

    # 6. Khách hàng gần đây
    recent_sessions = (
        PhienSuDung.objects.filter(khach_hang__isnull=False)
        .select_related("khach_hang__tai_khoan")
        .order_by("-thoi_gian_bat_dau")[:50]
    )

    recent_customers = []
    seen_ids: set[int] = set()

    for session in recent_sessions:
        kh = session.khach_hang
        if not kh:
            continue

        if kh.pk in seen_ids:
            continue
        seen_ids.add(kh.pk)

        is_online = active_sessions_qs.filter(khach_hang=kh).exists()

        recent_customers.append(
            {
                "name": kh.username,
                "last_time": session.thoi_gian_bat_dau,
                "is_online": is_online,
            }
        )

        if len(recent_customers) >= 5:
            break

    context = {
        "total_machines": total_machines,
        "active_machines": active_machines,
        "free_machines": max(total_machines - active_machines, 0),
        "usage_rate": usage_rate,
        "today_revenue": today_revenue,
        "online_customers_count": online_customers_count,
        "weekly_revenue": daily_revenue,   # dùng key mới
        "donut_dasharray": donut_dasharray,
        "recent_customers": recent_customers,
    }

    return render(request, "quanly/pos.html", context)


@cashier_access_required
def order_view(request):
    """View để hiển thị trang Order dịch vụ."""
    return render(request, 'quanly/order.html')


@cashier_access_required
def retail_order_view(request):
    """View để hiển thị trang POS Bán Lẻ chuyên dụng."""
    return render(request, 'quanly/retail_order.html')


@cashier_access_required
def inventory_view(request):
    """View để hiển thị trang Quản Lý Kho."""
    return render(request, 'quanly/inventory.html')
# <<< THAY THẾ TOÀN BỘ HÀM NÀY >>>
@cashier_access_required
def customer_management_view(request):
    """View hiển thị danh sách khách hàng với dữ liệu JSON đầy đủ."""

    is_online_subquery = PhienSuDung.objects.filter(
        khach_hang=OuterRef('pk'),
        trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA,
    )

    # Câu query tính toán chính xác Tổng Nạp và Tổng Chi
    customers = KhachHang.objects.select_related('tai_khoan').annotate(
        tong_nap_tinh_toan=Coalesce(
            Sum(
                'giaodichtaichinh__so_tien',
                filter=Q(giaodichtaichinh__loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.NAP_TIEN)
            ),
            Value(0),
            output_field=DecimalField()
        ),
        tong_chi_tieu_tinh_toan=Coalesce(
            Sum(
                'giaodichtaichinh__so_tien',
                filter=Q(giaodichtaichinh__loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_TK)
            ),
            Value(0),
            output_field=DecimalField()
        ),
        lan_cuoi_tinh_toan=Max('phiensudung__thoi_gian_bat_dau'),
        dang_online=Exists(is_online_subquery),
    ).order_by('-dang_online', '-lan_cuoi_tinh_toan')

    customer_data = []
    for c in customers:
        customer_data.append({
            "tai_khoan_id": c.pk,
            "username": c.username,
            "so_du": float(c.so_du),
            "tong_nap": float(c.tong_nap_tinh_toan), 
            "tong_chi_tieu": float(c.tong_chi_tieu_tinh_toan),
            "lan_cuoi": (
                c.lan_cuoi_tinh_toan.strftime('%H:%M %d/%m/%Y')
                if c.lan_cuoi_tinh_toan else "Chưa truy cập"
            ),
            "is_active": c.tai_khoan.is_active,
            "is_online": c.dang_online,
        })

    context = {
        'full_customer_data': customer_data,
    }
    return render(request, 'quanly/customer_management.html', context)
@cashier_access_required
def reports_view(request):
    """View để hiển thị trang Báo cáo và Lịch sử."""
    staffs = NhanVien.objects.select_related('tai_khoan').all()
    context = {
        'staff_list': staffs
    }
    return render(request, 'quanly/reports.html', context)


@cashier_access_required
def machine_map_view(request):
    return render(request, "quanly/machine_map.html")


def _time_ago_label(dt):
    if not dt:
        return "Không xác định"
    now = timezone.now()
    diff = now - dt
    seconds = diff.total_seconds()
    if seconds < 60:
        return "Vừa xong"
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} phút trước"
    hours = int(minutes // 60)
    if hours < 24:
        return f"{hours} tiếng trước"
    days = int(hours // 24)
    return f"{days} ngày trước"


def client_machine_view(request, pk):
    """View hiển thị màn hình client theo từng máy."""
    may = get_object_or_404(May, pk=pk)

    phien_dang_chay = PhienSuDung.objects.filter(
        may=may,
        trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA
    ).first()

    context = {
        'may': may,
        'phien_id': phien_dang_chay.id if phien_dang_chay else None,
        'khach_hang_ten': (
            phien_dang_chay.khach_hang.username
            if (phien_dang_chay and phien_dang_chay.khach_hang)
            else "Khách Vãng Lai"
        ),
        'thoi_gian_bat_dau': (
            phien_dang_chay.thoi_gian_bat_dau.isoformat()
            if phien_dang_chay else None
        ),
    }
    return render(request, 'quanly/client_screen.html', context)
