# quanly/api_views.py
import traceback
import logging
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

# Django Core
from django.urls import reverse_lazy
from django.utils import timezone
from django.db import IntegrityError, transaction
from django.db.models import Sum, Prefetch, F, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.contrib.auth import get_user_model
from django.forms import ValidationError

# Django Rest Framework
from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.authentication import SessionAuthentication, BasicAuthentication

# Channels (Websockets)
from asgiref.sync import async_to_sync, sync_to_async
from channels.layers import get_channel_layer

# App Imports
from accounts.models import TaiKhoan
from dashboard.api_views import DashboardSummaryAPIView
from .permissions import IsNhanVien

# Models
from .models import (
    May, PhienSuDung, NhanVien, HoaDon,
    CaLamViec, GiaoDichTaiChinh, LoaiCa,
    MenuItem, DonHangDichVu, ChiTietDonHang,
    NguyenLieu, PhieuKiemKe, ChiTietKiemKe, LichSuThayDoiKho,
    ThongBao, KhachHang, KhuyenMai, KhuyenMaiSuDung
)

# Serializers
from .serializers import (
    DonHangDichVuSerializer, KhuyenMaiSerializer, MaySerializer, 
    ChiTietPhienSerializer, CaLamViecSerializer, LoaiCaSerializer, 
    MenuItemSerializer, NguyenLieuSerializer, KhachHangSerializer, 
    TaoKhachHangSerializer, DoiMatKhauSerializer, ChiTietCaLamViecSerializer
)

logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# 1. HÀM HELPER & UTILS
# -----------------------------------------------------------------------------

def get_nhan_vien_object(request):
    """Lấy đối tượng NhanVien liên kết với user đang login."""
    return get_object_or_404(NhanVien, tai_khoan=request.user)

def get_current_shift(nhan_vien):
    """Lấy ca đang diễn ra của Nhân viên hiện tại."""
    try:
        return CaLamViec.objects.get(nhan_vien=nhan_vien, trang_thai=CaLamViec.TrangThai.DANG_DIEN_RA)
    except CaLamViec.DoesNotExist:
        return None

@sync_to_async
def create_inventory_notification_if_needed(nguyen_lieu_id, nguong_canh_bao=10):
    """Kiểm tra tồn kho và tạo thông báo mới nếu dưới ngưỡng (Async)."""
    try:
        nguyen_lieu = NguyenLieu.objects.get(pk=nguyen_lieu_id)
        if nguyen_lieu.so_luong_ton <= nguong_canh_bao:
            thoi_gian_canh_bao_lai = timezone.now() - timedelta(hours=24)
            admin_users = TaiKhoan.objects.filter(is_staff=True)
            
            for admin in admin_users:
                can_tao_moi = not ThongBao.objects.filter(
                    nguoi_nhan=admin,
                    loai_canh_bao='KHO',
                    thoi_gian_tao__gte=thoi_gian_canh_bao_lai
                ).exists()

                if can_tao_moi:
                    ThongBao.objects.create(
                        nguoi_nhan=admin,
                        tieu_de=f"CẢNH BÁO KHO: {nguyen_lieu.ten_nguyen_lieu} sắp hết!",
                        noi_dung=f"Nguyên liệu {nguyen_lieu.ten_nguyen_lieu} chỉ còn {nguyen_lieu.so_luong_ton} {nguyen_lieu.don_vi_tinh}. Cần nhập thêm.",
                        loai_canh_bao='KHO',
                        link_xu_ly=reverse_lazy('dashboard_inventory') 
                    )
            return True
        return False
    except NguyenLieu.DoesNotExist:
        return False
    except Exception as e:
        print(f"Lỗi tạo thông báo kho: {e}")
        return False

def _validate_and_calculate_promotion(ma_khuyen_mai, items_data_from_request):
    """
    Xử lý khuyến mãi GIẢM GIÁ (Trên đơn hàng).
    Trả về: (promotion_obj, total_before, total_after, discount_amount, message)
    """
    if not ma_khuyen_mai:
        return None, Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), "Không có mã khuyến mãi."

    try:
        promotion = KhuyenMai.objects.get(
            ma_khuyen_mai=ma_khuyen_mai, 
            is_active=True,
            loai_giam_gia__in=[KhuyenMai.LOAI_GIAM_GIA_CHOICES[0][0], KhuyenMai.LOAI_GIAM_GIA_CHOICES[1][0]]
        )
    except KhuyenMai.DoesNotExist:
        return None, Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), "Mã KM không hợp lệ hoặc không áp dụng cho đơn hàng."

    current_time = timezone.now()
    if not (promotion.ngay_bat_dau <= current_time <= promotion.ngay_ket_thuc):
        return None, Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), "Mã khuyến mãi đã hết hạn."

    if promotion.chu_ky_lap_lai == 'HANG_TUAN':
        current_day = current_time.isoweekday()
        if promotion.ngay_trong_tuan:
            allowed = [int(d) for d in promotion.ngay_trong_tuan.split(',') if d.isdigit()]
            if current_day not in allowed:
                return None, Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), "Mã KM không áp dụng hôm nay."
    
    # Tính tổng tiền trước giảm
    item_ids = [item['id'] for item in items_data_from_request]
    menu_items_qs = MenuItem.objects.filter(id__in=item_ids)
    menu_items_lookup = {item.id: item for item in menu_items_qs}

    total_before = Decimal('0.00')
    for item_data in items_data_from_request:
        menu_item = menu_items_lookup.get(item_data.get('id'))
        if menu_item:
            sl = int(item_data.get('so_luong', 0))
            if sl > 0:
                total_before += menu_item.don_gia * sl

    if total_before == 0:
        return promotion, total_before, total_before, Decimal('0.00'), "Không có sản phẩm để áp dụng."

    # Tính tiền giảm
    discount = Decimal('0.00')
    if promotion.loai_giam_gia == 'PHAN_TRAM':
        discount = total_before * Decimal(str(promotion.gia_tri / 100))
    elif promotion.loai_giam_gia == 'SO_TIEN':
        discount = Decimal(str(promotion.gia_tri))

    total_after = total_before - discount
    if total_after < 0:
        total_after = Decimal('0.00')
        discount = total_before
    
    return promotion, total_before, total_after, discount, "Áp dụng khuyến mãi thành công."

def _validate_and_apply_topup_promotion(ma_khuyen_mai, so_tien_nap_goc, khach_hang):
    """
    Xử lý khuyến mãi NẠP TIỀN (Bonus).
    Trả về: (bonus_amount, message, promotion_obj)
    """
    if not ma_khuyen_mai:
        return Decimal('0.00'), "Không có mã khuyến mãi.", None

    try:
        promotion = KhuyenMai.objects.get(
            ma_khuyen_mai=ma_khuyen_mai, 
            is_active=True,
            loai_giam_gia='BONUS_NAP_TIEN'
        )
    except KhuyenMai.DoesNotExist:
        return Decimal('0.00'), "Mã KM nạp tiền không hợp lệ.", None

    current_time = timezone.now()
    if not (promotion.ngay_bat_dau <= current_time <= promotion.ngay_ket_thuc):
        return Decimal('0.00'), "Mã khuyến mãi đã hết hạn.", None

    if promotion.chu_ky_lap_lai == 'HANG_TUAN':
        current_day = current_time.isoweekday()
        if promotion.ngay_trong_tuan:
            allowed = [int(d) for d in promotion.ngay_trong_tuan.split(',') if d.isdigit()]
            if current_day not in allowed:
                return Decimal('0.00'), "Mã KM không áp dụng hôm nay.", None
    
    if not promotion.loai_bonus_nap_tien:
        return Decimal('0.00'), "Mã lỗi: Chưa cấu hình loại bonus.", None

    if promotion.luot_su_dung_toi_da_moi_khach > 0:
        used_count = KhuyenMaiSuDung.objects.filter(khuyen_mai=promotion, khach_hang=khach_hang).count()
        if used_count >= promotion.luot_su_dung_toi_da_moi_khach:
            return Decimal('0.00'), "Bạn đã hết lượt sử dụng mã này.", None

    bonus_amount = Decimal('0.00')
    if promotion.loai_bonus_nap_tien == 'PHAN_TRAM_BONUS':
        if promotion.gia_tri > 0:
            bonus_amount = so_tien_nap_goc * Decimal(str(promotion.gia_tri / 100))
    elif promotion.loai_bonus_nap_tien == 'SO_TIEN_BONUS':
        if promotion.gia_tri > 0:
            bonus_amount = Decimal(str(promotion.gia_tri))
    
    return bonus_amount, "Áp dụng khuyến mãi nạp tiền thành công.", promotion


# -----------------------------------------------------------------------------
# 2. API VIEWS
# -----------------------------------------------------------------------------

class DanhSachMayAPIView(generics.ListAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = MaySerializer
    
    def get_queryset(self):
        running_sessions = PhienSuDung.objects.filter(
            trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA
        ).select_related('khach_hang__tai_khoan')

        return May.objects.select_related('loai_may').prefetch_related(
            Prefetch('cac_phien_su_dung', queryset=running_sessions, to_attr='phien_dang_chay_prefetched')
        ).order_by('ten_may')

class DanhSachLoaiCaAPIView(generics.ListAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsAuthenticated] 
    queryset = LoaiCa.objects.all().order_by('gio_bat_dau')
    serializer_class = LoaiCaSerializer

class MenuAPIView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    queryset = MenuItem.objects.filter(is_available=True).select_related('danh_muc').order_by('danh_muc__ten_danh_muc', 'ten_mon')
    serializer_class = MenuItemSerializer

class CaLamViecHienTaiAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get(self, request, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        if not ca_hien_tai:
            return Response({'message': 'Nhân viên chưa bắt đầu ca làm việc.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = CaLamViecSerializer(ca_hien_tai)
        return Response(serializer.data, status=status.HTTP_200_OK)

class BatDauCaAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, format=None):
        nhan_vien = get_nhan_vien_object(request)
        if get_current_shift(nhan_vien):
            return Response({'error': 'Bạn đã có một ca đang diễn ra.'}, status=status.HTTP_400_BAD_REQUEST)

        loai_ca_id = request.data.get('loai_ca_id')
        tien_mat_str = request.data.get('tien_mat_ban_dau', '0')
        try:
            loai_ca = LoaiCa.objects.get(pk=loai_ca_id)
            tien_mat_ban_dau = Decimal(tien_mat_str)
        except LoaiCa.DoesNotExist:
            return Response({'error': 'Loại ca không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)
        except (InvalidOperation, ValueError):
            return Response({'error': 'Số tiền mặt ban đầu không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        ca_moi = CaLamViec.objects.create(
            nhan_vien=nhan_vien, loai_ca=loai_ca,
            tien_mat_ban_dau=tien_mat_ban_dau,
            thoi_gian_bat_dau_thuc_te=timezone.now(),
            ngay_lam_viec=timezone.now().date()
        )

        # Bàn giao máy từ ca trước
        phien_can_ban_giao = PhienSuDung.objects.filter(
            trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA,
            ca_lam_viec__trang_thai=CaLamViec.TrangThai.DA_KET_THUC
        )
        so_luong_phien_ban_giao = phien_can_ban_giao.update(ca_lam_viec=ca_moi)

        serializer = CaLamViecSerializer(ca_moi)
        response_data = serializer.data
        response_data['message_ban_giao'] = f"Đã nhận bàn giao {so_luong_phien_ban_giao} máy đang chạy từ ca trước."
        return Response(response_data, status=status.HTTP_201_CREATED)

class KetThucCaAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        
        if not ca_hien_tai:
            return Response({'error': 'Không có ca nào đang diễn ra để kết thúc.'}, status=status.HTTP_404_NOT_FOUND)

        tien_mat_cuoi_ca_str = (
    request.data.get('tien_mat_cuoi_ca') or
    request.data.get('tien_mat_thuc_te') or
    '0'
)

        try:
            tien_mat_cuoi_ca_nv_nhap = Decimal(tien_mat_cuoi_ca_str)
        except (InvalidOperation, ValueError):
            return Response({'error': 'Số tiền mặt cuối ca không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        # Tính doanh thu
        giao_dich_thu_tien = GiaoDichTaiChinh.objects.filter(
            ca_lam_viec=ca_hien_tai,
            loai_giao_dich__in=[
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_HOA_DON,
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE,
                GiaoDichTaiChinh.LoaiGiaoDich.NAP_TIEN
            ]
        )
        tong_doanh_thu_he_thong = giao_dich_thu_tien.aggregate(total=Sum('so_tien'))['total'] or Decimal('0.00')

        tien_mat_ly_thuyet = ca_hien_tai.tien_mat_ban_dau + tong_doanh_thu_he_thong
        chenh_lech = tien_mat_cuoi_ca_nv_nhap - tien_mat_ly_thuyet

        ca_hien_tai.thoi_gian_ket_thuc_thuc_te = timezone.now()
        ca_hien_tai.trang_thai = CaLamViec.TrangThai.DA_KET_THUC
        ca_hien_tai.tien_mat_cuoi_ca = tien_mat_cuoi_ca_nv_nhap
        ca_hien_tai.tong_doanh_thu_he_thong = tong_doanh_thu_he_thong
        ca_hien_tai.chenh_lech = chenh_lech
        ca_hien_tai.save()

        # Cảnh báo chênh lệch
        if abs(chenh_lech) >= 50000:
            loai_chenh_lech = "THIẾU" if chenh_lech < 0 else "THỪA"
            admin_users = TaiKhoan.objects.filter(is_staff=True)
            for admin in admin_users:
                ThongBao.objects.create(
                    nguoi_nhan=admin,
                    tieu_de=f"CẢNH BÁO TIỀN: Ca {ca_hien_tai.nhan_vien.tai_khoan.username} có chênh lệch {loai_chenh_lech}",
                    noi_dung=f"Ca kết thúc lúc {timezone.localtime(ca_hien_tai.thoi_gian_ket_thuc_thuc_te).strftime('%H:%M')} lệch: {abs(chenh_lech):,.0f} VNĐ.",
                    loai_canh_bao='TIEN',
                    link_xu_ly=reverse_lazy('dashboard_reports') 
                )
                
        # WebSocket Signal
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)(
            "dashboard_summary",
            {"type": "new_notification_signal"},
        )
        
        serializer = CaLamViecSerializer(ca_hien_tai)
        return Response(serializer.data, status=status.HTTP_200_OK)

class MoMayAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, pk, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        if not ca_hien_tai:
            return Response({'error': 'Bạn phải bắt đầu ca làm việc.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            may = May.objects.select_for_update().get(pk=pk)
            if may.trang_thai != May.TrangThai.TRONG:
                return Response({'error': f'Máy {may.ten_may} đang được sử dụng.'}, status=status.HTTP_400_BAD_REQUEST)

            khach_hang_id = request.data.get('khach_hang_id', None)
            khach_hang = None
            hinh_thuc = PhienSuDung.HinhThuc.TRA_SAU

            if khach_hang_id:
                try:
                    khach_hang = KhachHang.objects.get(pk=khach_hang_id)
                    hinh_thuc = PhienSuDung.HinhThuc.TRA_TRUOC
                    if khach_hang.so_du <= 0:
                        return Response({'error': 'Số dư không đủ để mở máy.'}, status=status.HTTP_400_BAD_REQUEST)
                except KhachHang.DoesNotExist:
                    return Response({'error': 'Khách hàng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

            PhienSuDung.objects.create(
                may=may,
                nhan_vien_mo_phien=nhan_vien,
                ca_lam_viec=ca_hien_tai,
                khach_hang=khach_hang,
                hinh_thuc=hinh_thuc
            )

            may.trang_thai = May.TrangThai.DANG_SU_DUNG
            may.save()

            # Websocket Update
            channel_layer = get_channel_layer()
            new_summary = DashboardSummaryAPIView().calculate_summary() 
            async_to_sync(channel_layer.group_send)(
                "dashboard_summary", {"type": "send_summary_update", "data": new_summary}
            )
            
            msg = f"Đã mở máy {may.ten_may}" + (f" cho {khach_hang.username}" if khach_hang else "")
            return Response({'success': msg})
            
        except May.DoesNotExist:
            return Response({'error': 'Không tìm thấy máy.'}, status=status.HTTP_404_NOT_FOUND)

class ChiTietPhienAPIView(generics.RetrieveAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = ChiTietPhienSerializer
    lookup_field = 'pk'
    queryset = PhienSuDung.objects.filter(trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA).prefetch_related('cac_don_hang__chi_tiet__mon')

class KetThucPhienAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, pk, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        
        if not ca_hien_tai:
            return Response({'error': 'Không có ca làm việc đang hoạt động.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            phien = PhienSuDung.objects.select_for_update().select_related(
                'may__loai_may', 'khach_hang__tai_khoan'
            ).get(pk=pk, trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA)

            if phien.ca_lam_viec != ca_hien_tai:
                return Response({'error': 'Bạn không có quyền xử lý phiên này.'}, status=status.HTTP_403_FORBIDDEN) 

            phien.thoi_gian_ket_thuc = timezone.now()
            duration_seconds = (phien.thoi_gian_ket_thuc - phien.thoi_gian_bat_dau).total_seconds()
            duration_hours = Decimal(duration_seconds) / Decimal(3600)

            tien_gio = duration_hours * phien.may.loai_may.don_gia_gio
            
            don_hang_chua_tt = phien.cac_don_hang.filter(da_thanh_toan=False)
            tien_dich_vu = don_hang_chua_tt.aggregate(total=Sum('tong_tien'))['total'] or Decimal('0.00')
            tong_tien_giam_gia = don_hang_chua_tt.aggregate(total=Sum('tien_giam_gia'))['total'] or Decimal('0.00')

            tong_cong = tien_gio + tien_dich_vu

            hoa_don = HoaDon.objects.create(
                phien_su_dung=phien, ca_lam_viec=ca_hien_tai,
                tong_tien_gio=tien_gio, 
                tong_tien_dich_vu=tien_dich_vu,
                tien_giam_gia=tong_tien_giam_gia,
                tong_cong=tong_cong, 
                da_thanh_toan=True
            )

            khach_hang = phien.khach_hang
            if khach_hang:
                if khach_hang.so_du < tong_cong:
                    transaction.set_rollback(True)
                    return Response({
                        'error': f'Số dư {khach_hang.username} không đủ. Cần {tong_cong:,.0f}, có {khach_hang.so_du:,.0f}.'
                    }, status=status.HTTP_400_BAD_REQUEST)

                KhachHang.objects.filter(pk=khach_hang.pk).update(so_du=F('so_du') - tong_cong)
                GiaoDichTaiChinh.objects.create(
                    ca_lam_viec=ca_hien_tai, hoa_don=hoa_don, khach_hang=khach_hang,
                    loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_TK,
                    so_tien=tong_cong
                )
            else:
                GiaoDichTaiChinh.objects.create(
                    ca_lam_viec=ca_hien_tai, hoa_don=hoa_don,
                    loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_HOA_DON,
                    so_tien=tong_cong
                )

            don_hang_chua_tt.update(da_thanh_toan=True)
            
            phien.may.trang_thai = May.TrangThai.TRONG
            phien.may.save()
            phien.trang_thai = PhienSuDung.TrangThai.DA_KET_THUC
            phien.save()

            # Websocket
            channel_layer = get_channel_layer()
            new_summary = DashboardSummaryAPIView().calculate_summary() 
            async_to_sync(channel_layer.group_send)(
                "dashboard_summary", {"type": "send_summary_update", "data": new_summary}
            )
            
            return Response({
                'success': 'Thanh toán thành công!',
                'hoa_don': {
                    'id': hoa_don.id, 
                    'tong_tien': hoa_don.tong_cong,
                    'tien_giam_gia': hoa_don.tien_giam_gia
                }
            })
            
        except PhienSuDung.DoesNotExist:
            return Response({'error': 'Phiên không tồn tại hoặc đã kết thúc.'}, status=status.HTTP_404_NOT_FOUND)

class TaoDonHangAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        if not ca_hien_tai:
            return Response({'error': 'Không có ca làm việc đang hoạt động.'}, status=status.HTTP_400_BAD_REQUEST)

        items = request.data.get('items')
        loai_don_hang = request.data.get('loai_don_hang') # GHI_NO hoặc BAN_LE
        phien_id = request.data.get('phien_id')
        ma_khuyen_mai = request.data.get('ma_khuyen_mai', None)

        if not items or not isinstance(items, list) or loai_don_hang not in [DonHangDichVu.LoaiDonHang.GHI_NO, DonHangDichVu.LoaiDonHang.BAN_LE]:
            return Response({'error': 'Dữ liệu không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        phien_su_dung = None
        is_paid = (loai_don_hang == DonHangDichVu.LoaiDonHang.BAN_LE)
        final_loai = loai_don_hang

        # 1. Xác định phiên
        if phien_id:
            try:
                phien_su_dung = PhienSuDung.objects.get(pk=phien_id, trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA)
                is_paid = False # Order trong phiên luôn là nợ
                final_loai = DonHangDichVu.LoaiDonHang.GHI_NO
            except PhienSuDung.DoesNotExist:
                return Response({'error': 'Phiên không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

        # 2. Khuyến mãi
        promotion_obj, total_goc, total_sau_giam, discount_amt, promo_msg = \
            _validate_and_calculate_promotion(ma_khuyen_mai, items)
        
        if ma_khuyen_mai and not promotion_obj:
            return Response({'error': promo_msg}, status=status.HTTP_400_BAD_REQUEST)
        
        final_amount = total_sau_giam

        # 3. Tạo đơn & Trừ kho
        item_ids = [i['id'] for i in items]
        menu_items = {i.id: i for i in MenuItem.objects.filter(id__in=item_ids).prefetch_related('dinh_luong__nguyen_lieu')}
        details = []

        for item in items:
            mon = menu_items.get(item.get('id'))
            if not mon: continue
            qty = int(item.get('so_luong', 0))
            if qty <= 0: continue

            details.append(ChiTietDonHang(mon=mon, so_luong=qty, thanh_tien=mon.don_gia * qty))

            # Trừ kho
            for dl in mon.dinh_luong.all():
                nl_id = dl.nguyen_lieu.pk
                tru = dl.so_luong_can * qty
                NguyenLieu.objects.filter(pk=nl_id).update(so_luong_ton=F('so_luong_ton') - tru)
                async_to_sync(create_inventory_notification_if_needed)(nl_id)

        if not details:
            transaction.set_rollback(True)
            return Response({'error': 'Không có sản phẩm hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        don_hang = DonHangDichVu.objects.create(
            ca_lam_viec=ca_hien_tai,
            phien_su_dung=phien_su_dung,
            loai_don_hang=final_loai,
            da_thanh_toan=is_paid,
            khuyen_mai=promotion_obj,
            tien_giam_gia=discount_amt,
            tong_tien=Decimal('0.00')
        )
        
        for d in details: d.don_hang = don_hang
        ChiTietDonHang.objects.bulk_create(details)
        
        don_hang.calculate_total()
        final_amount = don_hang.tong_tien # Lấy lại giá trị chuẩn sau khi model tính toán

        # 4. Thanh toán ngay (Bán lẻ)
        if is_paid:
            GiaoDichTaiChinh.objects.create(
                ca_lam_viec=ca_hien_tai,
                don_hang_le=don_hang,
                loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE,
                so_tien=final_amount,
                ghi_chu=f"Thanh toán lẻ #{don_hang.id}"
            )
            # Cộng doanh thu vào ca
            CaLamViec.objects.filter(pk=ca_hien_tai.pk).update(
                tong_doanh_thu_he_thong=F('tong_doanh_thu_he_thong') + final_amount
            )

        # Websocket
        channel_layer = get_channel_layer()
        new_summary = DashboardSummaryAPIView().calculate_summary() 
        async_to_sync(channel_layer.group_send)(
            "dashboard_summary", {"type": "send_summary_update", "data": new_summary}
        )

        return Response({
            'success': 'Tạo đơn hàng thành công!', 
            'don_hang_id': don_hang.id,
            'tong_tien_goc': total_goc,
            'tien_giam_gia': discount_amt,
            'tong_tien_cuoi': final_amount,
            'message': promo_msg,
            'requires_manual_pay': not is_paid 
        }, status=status.HTTP_201_CREATED)

class NhanVienNoDichVuListAPIView(generics.ListAPIView):
    """API lấy danh sách các Order dịch vụ đang GHI_NO (chưa thanh toán)."""
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = DonHangDichVuSerializer

    def get_queryset(self):
        nhan_vien = get_nhan_vien_object(self.request)
        ca_hien_tai = get_current_shift(nhan_vien)

        if not ca_hien_tai:
            return DonHangDichVu.objects.none()

        return DonHangDichVu.objects.select_related(
            'phien_su_dung__may', 'khuyen_mai', 'ca_lam_viec'
        ).prefetch_related('chi_tiet__mon').filter(
            ca_lam_viec=ca_hien_tai,
            da_thanh_toan=False,
            phien_su_dung__isnull=False 
        ).order_by('-id')

class ThanhToanNoDichVuAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, pk, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        if not ca_hien_tai:
            return Response({'error': 'Không có ca làm việc đang hoạt động.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            don_hang = DonHangDichVu.objects.select_for_update().get(
                pk=pk, da_thanh_toan=False, ca_lam_viec=ca_hien_tai,
                loai_don_hang=DonHangDichVu.LoaiDonHang.GHI_NO
            )
        except DonHangDichVu.DoesNotExist:
            return Response({'error': 'Order không tồn tại hoặc đã thanh toán.'}, status=status.HTTP_404_NOT_FOUND)

        so_tien = don_hang.tong_tien
        
        # Giao dịch tài chính
        GiaoDichTaiChinh.objects.create(
            ca_lam_viec=ca_hien_tai,
            don_hang_le=don_hang,
            loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE,
            so_tien=so_tien,
            ghi_chu=f"Thanh toán nợ #{don_hang.id}"
        )

        don_hang.da_thanh_toan = True
        don_hang.save(update_fields=['da_thanh_toan'])
        
        # Update doanh thu ca (SỬA TÊN FIELD CHO ĐÚNG)
        CaLamViec.objects.filter(pk=ca_hien_tai.pk).update(
            tong_doanh_thu_he_thong=F('tong_doanh_thu_he_thong') + so_tien 
        )
        
        # Websocket
        channel_layer = get_channel_layer()
        new_summary = DashboardSummaryAPIView().calculate_summary() 
        async_to_sync(channel_layer.group_send)(
            "dashboard_summary", {"type": "send_summary_update", "data": new_summary}
        )

        return Response({'success': f'Đã thanh toán {so_tien:,.0f} VNĐ'})

class DanhSachNguyenLieuAPIView(generics.ListAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = NguyenLieuSerializer
    queryset = NguyenLieu.objects.all().order_by('ten_nguyen_lieu')

class BaoHongNguyenLieuAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, pk, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        if not ca_hien_tai: return Response({'error': 'Bạn phải bắt đầu ca làm việc.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            nguyen_lieu = NguyenLieu.objects.get(pk=pk)
        except NguyenLieu.DoesNotExist:
            return Response({'error': 'Nguyên liệu không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

        try:
            so_luong = float(request.data.get('so_luong', 0))
            ly_do = request.data.get('ly_do', '')
            if so_luong <= 0 or not ly_do: raise ValueError
        except (ValueError, TypeError):
            return Response({'error': 'Dữ liệu không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        NguyenLieu.objects.filter(pk=pk).update(so_luong_ton=F('so_luong_ton') - so_luong)
        LichSuThayDoiKho.objects.create(
            ca_lam_viec=ca_hien_tai, nhan_vien=nhan_vien,
            nguyen_lieu=nguyen_lieu, so_luong_thay_doi=-so_luong,
            loai_thay_doi=LichSuThayDoiKho.LoaiThayDoi.HUY_HANG,
            ly_do=ly_do
        )

        async_to_sync(create_inventory_notification_if_needed)(nguyen_lieu.pk) 
        nguyen_lieu.refresh_from_db()
        return Response(NguyenLieuSerializer(nguyen_lieu).data)

class KiemKeCuoiCaAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        
        if not ca_hien_tai:
            return Response({'error': 'Không có ca làm việc nào đang diễn ra.'}, status=status.HTTP_400_BAD_REQUEST)

        if PhieuKiemKe.objects.filter(ca_lam_viec=ca_hien_tai).exists():
            return Response({'error': 'Ca làm việc này đã được kiểm kê.'}, status=status.HTTP_400_BAD_REQUEST)

        items_data = request.data.get('items', [])
        if not items_data:
            return Response({'error': 'Không có dữ liệu kiểm kê.'}, status=status.HTTP_400_BAD_REQUEST)

        phieu = PhieuKiemKe.objects.create(ca_lam_viec=ca_hien_tai, nhan_vien=nhan_vien, da_xac_nhan=False)
        nl_ids = [i['nguyen_lieu_id'] for i in items_data]
        nl_map = NguyenLieu.objects.in_bulk(nl_ids)
        details = []

        for item in items_data:
            nl = nl_map.get(item['nguyen_lieu_id'])
            if not nl: continue
            ton_he_thong = float(nl.so_luong_ton)
            ton_thuc_te = float(item.get('ton_thuc_te', 0))
            details.append(ChiTietKiemKe(
                phieu_kiem_ke=phieu, nguyen_lieu=nl,
                ton_he_thong=ton_he_thong, ton_thuc_te=ton_thuc_te,
                chenh_lech=ton_thuc_te - ton_he_thong
            ))

        ChiTietKiemKe.objects.bulk_create(details)
        return Response({'success': 'Đã gửi báo cáo kiểm kê.'}, status=status.HTTP_201_CREATED)

class KhachHangListCreateAPIView(generics.ListCreateAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get(self, request, format=None):
        get_nhan_vien_object(request) # Check auth
        khs = KhachHang.objects.select_related('tai_khoan').all().order_by('tai_khoan__username')
        return Response(KhachHangSerializer(khs, many=True).data)

    @transaction.atomic
    def post(self, request, format=None):
        get_nhan_vien_object(request) # Check auth
        serializer = TaoKhachHangSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            user = TaiKhoan.objects.create_user(username=data['username'], password=data['password'])
            kh = KhachHang.objects.create(tai_khoan=user)
            return Response(KhachHangSerializer(kh).data, status=status.HTTP_201_CREATED)
        except IntegrityError as e:
            return Response({'error': f'Lỗi: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': 'Lỗi Server.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class KhachHangDetailAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get_object(self, pk):
        try: return KhachHang.objects.get(pk=pk)
        except KhachHang.DoesNotExist: raise Http404

    def patch(self, request, pk, format=None):
        get_nhan_vien_object(request)
        kh = self.get_object(pk)
        serializer = DoiMatKhauSerializer(data=request.data)
        if serializer.is_valid():
            kh.tai_khoan.set_password(serializer.validated_data['new_password'])
            kh.tai_khoan.save(update_fields=['password'])
            return Response({'success': 'Đổi mật khẩu thành công.'})
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk, format=None):
        get_nhan_vien_object(request)
        kh = self.get_object(pk)
        kh.tai_khoan.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

class NapTienAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, pk, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        if not ca_hien_tai:
            return Response({'error': 'Bạn phải bắt đầu ca làm việc.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            khach_hang = KhachHang.objects.get(pk=pk)
            so_tien_nap = Decimal(request.data.get('so_tien', '0'))
            if so_tien_nap <= 0: raise ValueError
        except (KhachHang.DoesNotExist, ValueError, InvalidOperation):
            return Response({'error': 'Dữ liệu nạp tiền không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        ma_km = request.data.get('ma_khuyen_mai', None)
        bonus, promo_msg, promo_obj = _validate_and_apply_topup_promotion(ma_km, so_tien_nap, khach_hang)

        if bonus == 0 and "thành công" not in promo_msg and ma_km:
             return Response({'error': promo_msg}, status=status.HTTP_400_BAD_REQUEST)

        KhachHang.objects.filter(pk=pk).update(so_du=F('so_du') + so_tien_nap + bonus)
        
        # Log Giao dịch
        GiaoDichTaiChinh.objects.create(
            ca_lam_viec=ca_hien_tai, khach_hang=khach_hang,
            loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.NAP_TIEN,
            so_tien=so_tien_nap, ghi_chu=f"Nạp gốc: {so_tien_nap:,.0f}"
        )
        if bonus > 0:
            GiaoDichTaiChinh.objects.create(
                ca_lam_viec=ca_hien_tai, khach_hang=khach_hang,
                loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.ADMIN_ADJUST,
                so_tien=bonus, ghi_chu=f"Bonus KM {ma_km}: {bonus:,.0f}"
            )
            if promo_obj:
                KhuyenMaiSuDung.objects.create(khuyen_mai=promo_obj, khach_hang=khach_hang)

        # Websocket
        channel_layer = get_channel_layer()
        new_summary = DashboardSummaryAPIView().calculate_summary() 
        async_to_sync(channel_layer.group_send)(
            "dashboard_summary", {"type": "send_summary_update", "data": new_summary}
        )

        khach_hang.refresh_from_db()
        return Response({
            'success': f"Nạp {so_tien_nap:,.0f} thành công." + (f" + {bonus:,.0f} bonus!" if bonus else ""),
            'new_balance': khach_hang.so_du,
            'bonus_amount': bonus
        })

class LichSuCaAPIView(generics.ListAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = CaLamViecSerializer

    def get_queryset(self):
        nhan_vien = get_nhan_vien_object(self.request)
        qs = CaLamViec.objects.filter(
            trang_thai=CaLamViec.TrangThai.DA_KET_THUC, nhan_vien=nhan_vien
        ).select_related('nhan_vien__tai_khoan', 'loai_ca').order_by('-thoi_gian_ket_thuc_thuc_te')

        start = self.request.query_params.get('start_date')
        end = self.request.query_params.get('end_date')
        if start: qs = qs.filter(ngay_lam_viec__gte=start)
        if end: qs = qs.filter(ngay_lam_viec__lte=end)
        return qs

class TongQuanDoanhThuAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get(self, request, *args, **kwargs):
        nhan_vien = get_nhan_vien_object(request)
        end = datetime.now().date()
        start = end - timedelta(days=6)
        
        cac_ca = CaLamViec.objects.filter(nhan_vien=nhan_vien, ngay_lam_viec__range=[start, end])
        
        doanh_thu_ngay = GiaoDichTaiChinh.objects.filter(
            ca_lam_viec__in=cac_ca,
            loai_giao_dich__in=[
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_HOA_DON,
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE,
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_TK
            ]
        ).values('thoi_gian_giao_dich__date').annotate(total=Sum('so_tien')).order_by('thoi_gian_giao_dich__date')
        
        top_mon = ChiTietDonHang.objects.filter(don_hang__ca_lam_viec__in=cac_ca)\
            .values('mon__ten_mon').annotate(total_sold=Sum('so_luong')).order_by('-total_sold')[:5]

        total = GiaoDichTaiChinh.objects.filter(
            ca_lam_viec__in=cac_ca,
            loai_giao_dich__in=[GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_HOA_DON, GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE]
        ).aggregate(total=Sum('so_tien'))['total'] or 0
        
        count = HoaDon.objects.filter(ca_lam_viec__in=cac_ca).count()

        return Response({
            'summary': {
                'tong_doanh_thu': total,
                'so_hoa_don': count,
                'doanh_thu_trung_binh': total / count if count > 0 else 0
            },
            'doanh_thu_theo_ngay': [{'ngay': e['thoi_gian_giao_dich__date'].strftime('%Y-%m-%d'), 'total': e['total']} for e in doanh_thu_ngay],
            'top_mon_an': list(top_mon)
        })

class ChiTietCaAPIView(generics.RetrieveAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = ChiTietCaLamViecSerializer
    lookup_field = 'pk'
    
    def get_queryset(self):
        nhan_vien = get_nhan_vien_object(self.request)
        return CaLamViec.objects.filter(trang_thai=CaLamViec.TrangThai.DA_KET_THUC, nhan_vien=nhan_vien)

class XuatBaoCaoChiTietCaAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get(self, request, pk, *args, **kwargs):
        nhan_vien = get_nhan_vien_object(request)
        try:
            ca = CaLamViec.objects.get(pk=pk, nhan_vien=nhan_vien)
        except CaLamViec.DoesNotExist:
            return HttpResponse("Không tìm thấy ca làm việc.", status=404)
        
        # Note: Phần logic tạo Excel cần được implement cụ thể
        # Ở đây chỉ demo trả về file dummy hoặc sử dụng logic cũ của bạn
        response = HttpResponse(content_type='application/vnd.ms-excel')
        response['Content-Disposition'] = f'attachment; filename="BaoCaoCa_{pk}.xlsx"'
        return response

class CheckPromotionAPIView(APIView):
    """Kiểm tra mã KM đơn hàng (không tạo đơn)."""
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]

    def post(self, request, format=None):
        ma_km = request.data.get('ma_khuyen_mai')
        items = request.data.get('items')
        if not items or not isinstance(items, list):
            return Response({'error': 'Dữ liệu items lỗi.'}, status=status.HTTP_400_BAD_REQUEST)

        promo, before, after, discount, msg = _validate_and_calculate_promotion(ma_km, items)
        
        if not promo:
            return Response({'error': msg}, status=status.HTTP_400_BAD_REQUEST)
        
        return Response({
            'success': msg,
            'ma_khuyen_mai': promo.ma_khuyen_mai,
            'total_before_discount': before,
            'total_after_discount': after,
            'applied_discount_amount': discount,
            'mo_ta': promo.mo_ta
        })

class GetActiveTopupPromotionsAPIView(generics.ListAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = KhuyenMaiSerializer

    def get_queryset(self):
        now = timezone.now()
        qs = KhuyenMai.objects.filter(
            is_active=True,
            loai_giam_gia='BONUS_NAP_TIEN',
            ngay_bat_dau__lte=now,
            ngay_ket_thuc__gte=now
        )
        # Filter HANG_TUAN
        current_day = now.isoweekday()
        qs = qs.filter(
            Q(chu_ky_lap_lai='MOT_LAN') | 
            Q(chu_ky_lap_lai='HANG_NGAY') | 
            (Q(chu_ky_lap_lai='HANG_TUAN') & Q(ngay_trong_tuan__contains=str(current_day)))
        )
        return qs.order_by('-gia_tri')

class CheckTopupPromotionAPIView(APIView):
    """Kiểm tra mã KM nạp tiền (không nạp thật)."""
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]

    def post(self, request, pk, format=None):
        ma_km = request.data.get('ma_khuyen_mai')
        try:
            amount = Decimal(request.data.get('so_tien', '0'))
            kh = KhachHang.objects.get(pk=pk)
            if amount <= 0: raise ValueError
        except:
            return Response({'error': 'Dữ liệu không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        # FIX: Unpack 3 values (bonus, message, object)
        bonus, msg, _ = _validate_and_apply_topup_promotion(ma_km, amount, kh)
        
        if bonus == 0 and "thành công" not in msg:
            return Response({'error': msg}, status=status.HTTP_400_BAD_REQUEST)
        
        return Response({
            'success': msg,
            'original_amount': amount,
            'bonus_amount': bonus,
            'total_after_bonus': amount + bonus,
            'ma_khuyen_mai': ma_km
        })