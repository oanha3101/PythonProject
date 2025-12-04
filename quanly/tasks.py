# quanly/tasks.py

import os
import logging
from datetime import timedelta
from decimal import Decimal
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone
from django.core.exceptions import ObjectDoesNotExist

# Import Models
from .models import (
    CaLamViec,
    PhienSuDung,
    KhachHang,
    HoaDon,
    GiaoDichTaiChinh,
    May,
    ChiTietDonHang,
    DonHangDichVu,
)
# XÓA DÒNG IMPORT SAI Ở ĐÂY

# Import WebSockets utils
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

# ==============================
# ⚙️ Thiết lập logging (Ghi nhật ký lỗi/hoạt động)
# ==============================
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "auto_shutdown.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


# ==============================
# 💡 Hàm chính: Tự động kiểm tra và ngắt phiên
# ==============================
def auto_shutdown_prepaid_sessions():
    """
    Chạy định kỳ (ví dụ 30 giây/lần).
    Nhiệm vụ:
    1. Tính tiền giờ + dịch vụ hiện tại.
    2. Nếu Hết tiền -> Tắt máy, trừ tiền, lưu hóa đơn.
    3. Nếu Còn tiền -> Gửi thời gian còn lại xuống Client (để hiện cảnh báo).
    """
    # <<< THÊM DÒNG IMPORT ĐÚNG VÀO BÊN TRONG HÀM >>>
    from dashboard.api_views import DashboardSummaryAPIView

    shutdown_count = 0
    current_time = timezone.now()
    channel_layer = get_channel_layer()

    active_sessions = PhienSuDung.objects.filter(
        trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA
    ).select_related(
        "may__loai_may", 
        "khach_hang__tai_khoan",
        "ca_lam_viec"
    ).prefetch_related("cac_don_hang__chi_tiet")

    if not active_sessions.exists():
        return 0

    for phien in active_sessions:
        try:
            with transaction.atomic():
                may = phien.may
                khach_hang = phien.khach_hang

                # ===== A. TÍNH TOÁN CHI PHÍ HIỆN TẠI =====
                duration_seconds = (current_time - phien.thoi_gian_bat_dau).total_seconds()
                duration_hours = Decimal(duration_seconds) / Decimal(3600)
                
                tien_gio_hien_tai = duration_hours * may.loai_may.don_gia_gio

                don_hang_chua_tt = phien.cac_don_hang.filter(da_thanh_toan=False)
                tien_dich_vu_chua_tt = (
                    don_hang_chua_tt.aggregate(total=Sum("tong_tien"))["total"]
                    or Decimal("0.00")
                )

                tong_chi_phi = tien_gio_hien_tai + tien_dich_vu_chua_tt

                # ===== B. XỬ LÝ THEO LOẠI KHÁCH =====
                
                if phien.hinh_thuc == PhienSuDung.HinhThuc.TRA_TRUOC and khach_hang:
                    
                    so_du_con_lai = khach_hang.so_du - tong_chi_phi

                    if so_du_con_lai <= Decimal("100"): 
                        
                        phien.thoi_gian_ket_thuc = current_time
                        phien.trang_thai = PhienSuDung.TrangThai.DA_KET_THUC
                        may.trang_thai = May.TrangThai.TRONG
                        
                        may.save(update_fields=["trang_thai"])
                        phien.save(update_fields=["thoi_gian_ket_thuc", "trang_thai"])

                        async_to_sync(channel_layer.group_send)(
                            f"machine_{may.id}",
                            {
                                "type": "machine_signal",
                                "data": {"action": "LOCK", "reason": "Tài khoản đã hết tiền."}
                            }
                        )

                        tong_tien_giam_gia = (
                            don_hang_chua_tt.aggregate(total=Sum("tien_giam_gia"))["total"]
                            or Decimal("0.00")
                        )

                        hoa_don = HoaDon.objects.create(
                            phien_su_dung=phien,
                            ca_lam_viec=phien.ca_lam_viec,
                            tong_tien_gio=tien_gio_hien_tai,
                            tong_tien_dich_vu=tien_dich_vu_chua_tt,
                            tien_giam_gia=tong_tien_giam_gia,
                            tong_cong=tong_chi_phi,
                            da_thanh_toan=True,
                        )

                        KhachHang.objects.filter(pk=khach_hang.pk).update(
                            so_du=F("so_du") - tong_chi_phi
                        )

                        GiaoDichTaiChinh.objects.create(
                            ca_lam_viec=phien.ca_lam_viec,
                            hoa_don=hoa_don,
                            khach_hang=khach_hang,
                            loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_TK,
                            so_tien=tong_chi_phi,
                            ghi_chu="Auto shutdown: Hết tiền tài khoản"
                        )

                        CaLamViec.objects.filter(pk=phien.ca_lam_viec.pk).update(
                            tong_doanh_thu_he_thong=F("tong_doanh_thu_he_thong") + tong_chi_phi
                        )

                        don_hang_chua_tt.update(da_thanh_toan=True)

                        async_to_sync(channel_layer.group_send)(
                            "dashboard_summary",
                            {
                                "type": "send_summary_update",
                                "data": DashboardSummaryAPIView().calculate_summary(),
                            },
                        )

                        logger.info(f"[AUTO SHUTDOWN] Đã ngắt máy {may.ten_may} - Khách: {khach_hang.username}")
                        shutdown_count += 1

                    else:
                        if may.loai_may.don_gia_gio > 0:
                            seconds_left = float((so_du_con_lai / may.loai_may.don_gia_gio) * 3600)
                        else:
                            seconds_left = 999999

                        async_to_sync(channel_layer.group_send)(
                            f"machine_{may.id}",
                            {
                                "type": "machine_signal",
                                "data": {
                                    "action": "UPDATE_STATUS",
                                    "balance": float(so_du_con_lai),
                                    "remaining_seconds": int(seconds_left),
                                    "total_spent": float(tong_chi_phi)
                                }
                            }
                        )
                        
                        phien.thoi_gian_kiem_tra_lan_cuoi = current_time
                        phien.save(update_fields=["thoi_gian_kiem_tra_lan_cuoi"])

                else:
                    async_to_sync(channel_layer.group_send)(
                        f"machine_{may.id}",
                        {
                            "type": "machine_signal",
                            "data": {
                                "action": "UPDATE_STATUS",
                                "balance": "N/A",
                                "remaining_seconds": -1,
                                "total_spent": float(tong_chi_phi)
                            }
                        }
                    )

        except ObjectDoesNotExist as e:
            logger.warning(f"[WARN] Lỗi dữ liệu phiên #{phien.id}: {e}")
        except Exception as e:
            logger.error(f"[ERROR] Lỗi khi xử lý phiên #{phien.id}: {e}")

    return shutdown_count