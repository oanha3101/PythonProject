
# Cần cho Channels (FIXED)
from asgiref.sync import async_to_sync, sync_to_async
from channels.layers import get_channel_layer # <<< DÒNG NÀY PHẢI ĐƯỢC THÊM
from django.contrib.auth import authenticate
# Cần cho Django Forms (hoặc DRF Validation)

from django.forms import ValidationError # <<< DÒNG NÀY PHẢI ĐƯỢC THÊM
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from django.urls import reverse_lazy 
from django.utils import timezone
from django.db import IntegrityError, transaction
from django.db.models import Sum, Prefetch, F, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.authentication import SessionAuthentication, BasicAuthentication
# Thêm 2 dòng này vào ngay dưới các dòng import khác ở đầu file
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
from rest_framework.permissions import AllowAny 
from .utils import update_menu_item_availability_by_ingredient # <<< THAY ĐỔI DÒNG IMPORT NÀY
# Imports từ các app khác
from accounts import models
from accounts.models import TaiKhoan

from quanly.admin import DonHangDichVuAdmin
from .permissions import IsNhanVien

# Import Models
from .models import (
    May, PhienSuDung, NhanVien, HoaDon,
    CaLamViec, GiaoDichTaiChinh, LoaiCa,
    MenuItem, DonHangDichVu, ChiTietDonHang,
    NguyenLieu, PhieuKiemKe, ChiTietKiemKe, LichSuThayDoiKho,
    ThongBao, KhachHang, KhuyenMai, KhuyenMaiSuDung
)
from .serializers import (
    DonHangDichVuSerializer, KhuyenMaiSerializer, MaySerializer, 
    ChiTietPhienSerializer, CaLamViecSerializer,
    LoaiCaSerializer, MenuItemSerializer, NguyenLieuSerializer,
    KhachHangSerializer, TaoKhachHangSerializer, DoiMatKhauSerializer,
    ChiTietCaLamViecSerializer, ThongBaoSerializer,
    TinNhanSerializer # <<< THÊM DÒNG NÀY VÀO DANH SÁCH IMPORT
)
# -----------------------------------------------------------------------------
# 1. HÀM HELPER VÀ DECORATOR (Đã FIX)
# -----------------------------------------------------------------------------
# Gần các hàm helper khác

def get_nhan_vien_object(request):
    """Lấy đối tượng NhanVien liên kết với user đang login (raise 404 nếu không tồn tại)."""
    return get_object_or_404(NhanVien, tai_khoan=request.user)

def get_current_shift(nhan_vien):
    """Lấy ca đang diễn ra của Nhân viên hiện tại."""
    try:
        return CaLamViec.objects.get(nhan_vien=nhan_vien, trang_thai=CaLamViec.TrangThai.DANG_DIEN_RA)
    except CaLamViec.DoesNotExist:
        return None
def update_menu_item_availability_by_ingredient(nguyen_lieu_id):
    """
    Cập nhật trạng thái 'is_available' của các MenuItem dựa trên
    số lượng tồn kho của một nguyên liệu cụ thể.
    """
    try:
        nguyen_lieu = NguyenLieu.objects.get(pk=nguyen_lieu_id)
        
        # Tìm tất cả các món ăn có sử dụng nguyên liệu này
        items_to_check = MenuItem.objects.filter(dinh_luong__nguyen_lieu=nguyen_lieu).distinct().prefetch_related('dinh_luong__nguyen_lieu')
        
        for item in items_to_check:
            # Giả định món ăn có thể làm được
            can_be_made = True
            # Kiểm tra TẤT CẢ các nguyên liệu của món ăn này
            for dinh_luong in item.dinh_luong.all():
                if dinh_luong.nguyen_lieu.so_luong_ton < dinh_luong.so_luong_can:
                    can_be_made = False
                    break # Chỉ cần một nguyên liệu thiếu là đủ để dừng
            
            # Chỉ cập nhật vào database nếu trạng thái có thay đổi
            if item.is_available != can_be_made:
                item.is_available = can_be_made
                item.save(update_fields=['is_available'])
    except NguyenLieu.DoesNotExist:
        pass
@sync_to_async
def create_inventory_notification_if_needed(nguyen_lieu_id, nguong_canh_bao=10):
    """Kiểm tra tồn kho và tạo thông báo mới nếu dưới ngưỡng."""
    from datetime import timedelta
    from django.contrib.auth import get_user_model
    TaiKhoan = get_user_model()
    
    try:
        nguyen_lieu = NguyenLieu.objects.get(pk=nguyen_lieu_id)
        if nguyen_lieu.so_luong_ton <= nguong_canh_bao:
            thoi_gian_canh_bao_lai = timezone.now() - timedelta(hours=24)
            admin_users = TaiKhoan.objects.filter(is_staff=True)
            
            for admin in admin_users:
                can_tao_moi = not ThongBao.objects.filter(
                    nguoi_nhan=admin,
                    loai_canh_bao=ThongBao.LOAI_CANH_BAO_CHOICES[0][0], # 'KHO'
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
# Hàm helper ĐƯỢC SỬA (dành cho khuyến mãi giảm giá đơn hàng)
def _validate_and_calculate_promotion(ma_khuyen_mai, items_data_from_request):
    """
    Kiểm tra mã khuyến mãi GIẢM GIÁ (PHAN_TRAM, SO_TIEN) và tính toán giảm giá cho một tập hợp các món hàng.
    Trả về KhuyenMai object, tổng tiền trước giảm, tổng tiền sau giảm, số tiền giảm.
    """
    if not ma_khuyen_mai:
        return None, Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), "Không có mã khuyến mãi được cung cấp."

    try:
        # Chỉ lấy các khuyến mãi loại PHAN_TRAM hoặc SO_TIEN
        promotion = KhuyenMai.objects.get(
            ma_khuyen_mai=ma_khuyen_mai, 
            is_active=True,
            loai_giam_gia__in=[KhuyenMai.LOAI_GIAM_GIA_CHOICES[0][0], KhuyenMai.LOAI_GIAM_GIA_CHOICES[1][0]] # PHAN_TRAM, SO_TIEN
        )
    except KhuyenMai.DoesNotExist:
        return None, Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), "Mã khuyến mãi không tồn tại, không hoạt động hoặc không áp dụng cho đơn hàng."

    current_time = timezone.now()
    if not (promotion.ngay_bat_dau <= current_time <= promotion.ngay_ket_thuc):
        return None, Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), "Mã khuyến mãi đã hết hạn hoặc chưa bắt đầu."

    if promotion.chu_ky_lap_lai == KhuyenMai.LOAI_CHU_KY_CHOICES[2][0]: # 'HANG_TUAN'
        current_day_of_week = current_time.isoweekday() # Thứ 2 = 1, Chủ Nhật = 7
        if promotion.ngay_trong_tuan:
            allowed_days = [int(d) for d in promotion.ngay_trong_tuan.split(',') if d.isdigit()]
            if current_day_of_week not in allowed_days:
                return None, Decimal('0.00'), Decimal('0.00'), Decimal('0.00'), "Mã khuyến mãi không áp dụng vào ngày này."
    
    item_ids = [item['id'] for item in items_data_from_request]
    menu_items_qs = MenuItem.objects.filter(id__in=item_ids)
    menu_items_lookup = {item.id: item for item in menu_items_qs}

    total_before_discount = Decimal('0.00')
    for item_data in items_data_from_request:
        menu_item = menu_items_lookup.get(item_data.get('id'))
        if menu_item:
            so_luong_ban = int(item_data.get('so_luong', 0))
            if so_luong_ban > 0:
                total_before_discount += menu_item.don_gia * so_luong_ban

    if total_before_discount == Decimal('0.00'):
        return promotion, total_before_discount, total_before_discount, Decimal('0.00'), "Không có sản phẩm hợp lệ để áp dụng khuyến mãi."

    applied_discount_amount = Decimal('0.00')
    if promotion.loai_giam_gia == KhuyenMai.LOAI_GIAM_GIA_CHOICES[0][0]: # PHAN_TRAM
        applied_discount_amount = total_before_discount * Decimal(str(promotion.gia_tri / 100))
    elif promotion.loai_giam_gia == KhuyenMai.LOAI_GIAM_GIA_CHOICES[1][0]: # SO_TIEN
        applied_discount_amount = Decimal(str(promotion.gia_tri))

    total_after_discount = total_before_discount - applied_discount_amount
    if total_after_discount < 0:
        total_after_discount = Decimal('0.00')
        applied_discount_amount = total_before_discount
    
    return promotion, total_before_discount, total_after_discount, applied_discount_amount, "Áp dụng khuyến mãi thành công."
# Hàm helper ĐƯỢC SỬA (cho khuyến mãi nạp tiền)
def _validate_and_apply_topup_promotion(ma_khuyen_mai, so_tien_nap_goc, khach_hang):
    """
    Kiểm tra mã khuyến mãi BONUS_NAP_TIEN và tính toán tiền bonus.
    Trả về tiền bonus, thông báo lỗi/thành công.
    """
    if not ma_khuyen_mai:
        return Decimal('0.00'), "Không có mã khuyến mãi được cung cấp.", None # Thêm trả về promotion_obj

    try:
        promotion = KhuyenMai.objects.get(
            ma_khuyen_mai=ma_khuyen_mai, 
            is_active=True,
            loai_giam_gia=KhuyenMai.LOAI_GIAM_GIA_CHOICES[2][0] # Chỉ lấy loại BONUS_NAP_TIEN
        )
    except KhuyenMai.DoesNotExist:
        return Decimal('0.00'), "Mã khuyến mãi không tồn tại, không hoạt động hoặc không áp dụng cho nạp tiền.", None

    current_time = timezone.now()
    if not (promotion.ngay_bat_dau <= current_time <= promotion.ngay_ket_thuc):
        return Decimal('0.00'), "Mã khuyến mãi đã hết hạn hoặc chưa bắt đầu.", None

    if promotion.chu_ky_lap_lai == KhuyenMai.LOAI_CHU_KY_CHOICES[2][0]: # 'HANG_TUAN'
        current_day_of_week = current_time.isoweekday()
        if promotion.ngay_trong_tuan:
            allowed_days = [int(d) for d in promotion.ngay_trong_tuan.split(',') if d.isdigit()]
            if current_day_of_week not in allowed_days:
                return Decimal('0.00'), "Mã khuyến mãi không áp dụng vào ngày này.", None
    
    if not promotion.loai_bonus_nap_tien:
        return Decimal('0.00'), "Mã khuyến mãi nạp tiền chưa được cấu hình loại bonus.", None


    # Kiểm tra giới hạn số lượt sử dụng của mỗi khách hàng
    if promotion.luot_su_dung_toi_da_moi_khach > 0:
        used_count = KhuyenMaiSuDung.objects.filter(khuyen_mai=promotion, khach_hang=khach_hang).count()
        if used_count >= promotion.luot_su_dung_toi_da_moi_khach:
            return Decimal('0.00'), "Bạn đã sử dụng mã khuyến mãi này hết số lượt cho phép.", None

    bonus_amount = Decimal('0.00')
    
    # <<< SỬ DỤNG TRƯỜNG MỚI loai_bonus_nap_tien ĐỂ TÍNH TOÁN >>>
    if promotion.loai_bonus_nap_tien == KhuyenMai.LOAI_BONUS_NAP_TIEN_CHOICES[0][0]: # PHAN_TRAM_BONUS
        if promotion.gia_tri > 0:
            bonus_amount = so_tien_nap_goc * Decimal(str(promotion.gia_tri / 100))
    elif promotion.loai_bonus_nap_tien == KhuyenMai.LOAI_BONUS_NAP_TIEN_CHOICES[1][0]: # SO_TIEN_BONUS
        if promotion.gia_tri > 0:
            bonus_amount = Decimal(str(promotion.gia_tri))
    # <<< KẾT THÚC SỬ DỤNG TRƯỜNG MỚI >>>
    
    return bonus_amount, "Áp dụng khuyến mãi nạp tiền thành công.", promotion

# <<< THÊM API VIEW MỚI ĐỂ LẤY DANH SÁCH MÃ KHUYẾN MÃI NẠP TIỀN HỢP LỆ >>>
# <<< THAY THẾ TOÀN BỘ CLASS NÀY >>>
class GetActiveTopupPromotionsAPIView(generics.ListAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = KhuyenMaiSerializer

    def get_queryset(self):
        current_time = timezone.now()
        queryset = KhuyenMai.objects.filter(
            is_active=True,
            loai_giam_gia=KhuyenMai.LOAI_GIAM_GIA_CHOICES[2][0], # Chỉ loại BONUS_NAP_TIEN
            ngay_bat_dau__lte=current_time,
            ngay_ket_thuc__gte=current_time
        )
        
        current_day_of_week = current_time.isoweekday()
        
        # <<< SỬA LẠI CÂU LỆNH FILTER Ở ĐÂY (BỎ "models.") >>>
        queryset = queryset.filter(
            Q(chu_ky_lap_lai='MOT_LAN') | 
            Q(chu_ky_lap_lai='HANG_NGAY') | 
            (
                Q(chu_ky_lap_lai='HANG_TUAN') & 
                Q(ngay_trong_tuan__contains=str(current_day_of_week))
            )
        )
        return queryset.order_by('-gia_tri')
# <<< KẾT THÚC THÊM API VIEW MỚI >>>
# <<< KẾT THÚC HÀM HELPER MỚI >>>
# -----------------------------------------------------------------------------
# 2. CÁC API VIEWS CỦA POS (quảnly/)
# -----------------------------------------------------------------------------

# LƯU Ý: TẤT CẢ CÁC VIEWS DƯỚI ĐÂY ĐỀU ĐÃ ĐƯỢC ÁP DỤNG AUTH & PERMISSIONS TRỰC TIẾP


class DanhSachMayAPIView(generics.ListAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = MaySerializer
    
    def get_queryset(self):
        # Lấy phiên đang chạy của tất cả các máy
        running_sessions = PhienSuDung.objects.filter(
            trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA
        ).select_related('khach_hang__tai_khoan')

        return May.objects.select_related('loai_may').prefetch_related(
            Prefetch(
                'cac_phien_su_dung', # Tên trường related_name trong model May
                queryset=running_sessions,
                to_attr='phien_dang_chay_prefetched' # Tên này phải khớp với tên trong Serializer get_phien_dang_chay
            )
        ).order_by('ten_may')

class DanhSachLoaiCaAPIView(generics.ListAPIView):
    # Dùng Generic View đơn giản, không cần permission phức tạp, nhưng thêm vào cho đồng nhất
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsAuthenticated] 
    queryset = LoaiCa.objects.all().order_by('gio_bat_dau')
    serializer_class = LoaiCaSerializer

class MenuAPIView(generics.ListAPIView):
    permission_classes = [AllowAny]
    queryset = MenuItem.objects.filter(is_available=True).select_related('danh_muc').order_by('danh_muc__ten_danh_muc', 'ten_mon')
    serializer_class = MenuItemSerializer

class CaLamViecHienTaiAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get(self, request, format=None):
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper
        ca_hien_tai = get_current_shift(nhan_vien) # Gọi Helper
        if not ca_hien_tai:
            return Response({'message': 'Nhân viên chưa bắt đầu ca làm việc.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = CaLamViecSerializer(ca_hien_tai)
        return Response(serializer.data, status=status.HTTP_200_OK)

class BatDauCaAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, format=None):
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper
        if get_current_shift(nhan_vien): return Response({'error': 'Bạn đã có một ca đang diễn ra.'}, status=status.HTTP_400_BAD_REQUEST)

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

        phien_can_ban_giao = PhienSuDung.objects.filter(
            trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA,
            ca_lam_viec__trang_thai=CaLamViec.TrangThai.DA_KET_THUC
        )
        so_luong_phien_ban_giao = phien_can_ban_giao.update(ca_lam_viec=ca_moi)

        serializer = CaLamViecSerializer(ca_moi)
        response_data = serializer.data
        response_data['message_ban_giao'] = f"Đã nhận bàn giao {so_luong_phien_ban_giao} máy đang chạy từ ca trước."
        return Response(response_data, status=status.HTTP_201_CREATED)

# File: quanly/api_views.py

class MoMayAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, pk, format=None):
        from dashboard.api_views import DashboardSummaryAPIView
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper
        ca_hien_tai = get_current_shift(nhan_vien) # Gọi Helper
        if not ca_hien_tai:
            return Response({'error': 'Bạn phải bắt đầu ca làm việc.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            may = May.objects.select_for_update().get(pk=pk)
            if may.trang_thai != May.TrangThai.TRONG:
                return Response({'error': f'Máy {may.ten_may} không ở trạng thái sẵn sàng.'}, status=status.HTTP_400_BAD_REQUEST)

            khach_hang_id = request.data.get('khach_hang_id', None)
            khach_hang = None
            hinh_thuc = PhienSuDung.HinhThuc.TRA_SAU

            if khach_hang_id:
                try:
                    khach_hang = KhachHang.objects.get(pk=khach_hang_id)
                    hinh_thuc = PhienSuDung.HinhThuc.TRA_TRUOC
                    if khach_hang.so_du <= 0:
                        return Response({'error': f'Tài khoản "{khach_hang.username}" không đủ số dư để mở máy.'}, status=status.HTTP_400_BAD_REQUEST)

                    # <<< SỬA LỖI TẠI ĐÂY: KIỂM TRA KHÁCH HÀNG CÓ ĐANG ONLINE KHÔNG >>>
                    phien_dang_chay_cua_khach = PhienSuDung.objects.filter(
                        khach_hang=khach_hang,
                        trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA
                    ).first() # Dùng .first() để lấy đối tượng nếu có
                    
                    if phien_dang_chay_cua_khach:
                        ten_may_dang_dung = phien_dang_chay_cua_khach.may.ten_may
                        return Response(
                            {'error': f'Tài khoản "{khach_hang.username}" đã đăng nhập tại {ten_may_dang_dung}.'}, 
                            status=status.HTTP_400_BAD_REQUEST
                        )
                    # <<< KẾT THÚC SỬA LỖI >>>

                except KhachHang.DoesNotExist:
                    return Response({'error': 'Không tìm thấy tài khoản khách hàng này.'}, status=status.HTTP_404_NOT_FOUND)

            # 1. TẠO PHIÊN VÀ GÁN VÀO BIẾN phien_moi ĐỂ LẤY ID
            phien_moi = PhienSuDung.objects.create(
                may=may,
                nhan_vien_mo_phien=nhan_vien,
                ca_lam_viec=ca_hien_tai,
                khach_hang=khach_hang,
                hinh_thuc=hinh_thuc
            )

            # 2. CẬP NHẬT TRẠNG THÁI MÁY
            may.trang_thai = May.TrangThai.DANG_SU_DUNG
            may.save()

            message = f"Đã mở máy {may.ten_may} cho khách vãng lai."
            if khach_hang:
                message = f"Đã mở máy {may.ten_may} cho khách hàng \"{khach_hang.username}\"."
            
            # 3. GỬI TÍN HIỆU CẬP NHẬT DASHBOARD (ADMIN)
            channel_layer = get_channel_layer()
            new_summary_data = DashboardSummaryAPIView().calculate_summary() 
            async_to_sync(channel_layer.group_send)(
                "dashboard_summary",
                {"type": "send_summary_update", "data": new_summary_data},
            )

            # 4. GỬI TÍN HIỆU MỞ KHÓA CHO MÁY TRẠM (CLIENT)
            async_to_sync(channel_layer.group_send)(
                f"machine_{may.id}", 
                {
                    "type": "machine_signal",
                    "data": {
                        "action": "UNLOCK",
                        "customer": khach_hang.username if khach_hang else "Khách Vãng Lai",
                        "phien_id": phien_moi.id,
                        "start_time": str(timezone.now())
                    }
                }
            )
            
            return Response({'success': message})
            
        except May.DoesNotExist:
            return Response({'error': 'Không tìm thấy máy.'}, status=status.HTTP_404_NOT_FOUND)
class ChiTietPhienAPIView(generics.RetrieveAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = ChiTietPhienSerializer
    lookup_field = 'pk'
    # FIX: Bỏ dấu nháy đơn thừa
    queryset = PhienSuDung.objects.filter(trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA).prefetch_related('cac_don_hang__chi_tiet__mon')
# quanly/api_views.py

class KetThucCaAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, format=None):
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        
        if not ca_hien_tai:
            return Response({'error': 'Không có ca nào đang diễn ra để kết thúc.'}, status=status.HTTP_404_NOT_FOUND)

        # Lấy dữ liệu mới từ request
        tien_mat_cuoi_ca_str = request.data.get('tien_mat_cuoi_ca', '0')
        tien_chi_str = request.data.get('tong_tien_chi', '0') # <<< LẤY TIỀN CHI
        ghi_chu = request.data.get('ghi_chu_ca', '')          # <<< LẤY GHI CHÚ

        try:
            tien_mat_cuoi_ca_nv_nhap = Decimal(tien_mat_cuoi_ca_str)
            tong_tien_chi = Decimal(tien_chi_str) if tien_chi_str else Decimal('0') # <<< CHUYỂN ĐỔI TIỀN CHI
        except (InvalidOperation, ValueError):
            return Response({'error': 'Số tiền nhập vào không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        # Tính toán doanh thu từ các giao dịch
        giao_dich_thu_tien = GiaoDichTaiChinh.objects.filter(
            ca_lam_viec=ca_hien_tai,
            loai_giao_dich__in=[
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_HOA_DON,
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE,
                GiaoDichTaiChinh.LoaiGiaoDich.NAP_TIEN
            ]
        )
        tong_doanh_thu_he_thong = giao_dich_thu_tien.aggregate(total=Sum('so_tien'))['total'] or Decimal('0.00')

        # <<< CẬP NHẬT CÔNG THỨC TÍNH CHÊNH LỆCH >>>
        tien_mat_ly_thuyet = ca_hien_tai.tien_mat_ban_dau + tong_doanh_thu_he_thong - tong_tien_chi
        chenh_lech = tien_mat_cuoi_ca_nv_nhap - tien_mat_ly_thuyet

        # Lưu tất cả dữ liệu vào model
        ca_hien_tai.thoi_gian_ket_thuc_thuc_te = timezone.now()
        ca_hien_tai.trang_thai = CaLamViec.TrangThai.DA_KET_THUC
        ca_hien_tai.tien_mat_cuoi_ca = tien_mat_cuoi_ca_nv_nhap
        ca_hien_tai.tong_doanh_thu_he_thong = tong_doanh_thu_he_thong
        ca_hien_tai.tong_tien_chi = tong_tien_chi # <<< LƯU TIỀN CHI
        ca_hien_tai.ghi_chu_ca = ghi_chu         # <<< LƯU GHI CHÚ
        ca_hien_tai.chenh_lech = chenh_lech
        ca_hien_tai.save()

        # ... (Phần logic tạo thông báo giữ nguyên) ...
        nguong_chenh_lech = Decimal('50000.00')
        if abs(chenh_lech) >= nguong_chenh_lech:
            from django.contrib.auth import get_user_model
            TaiKhoan = get_user_model()
            loai_chenh_lech = "THIẾU" if chenh_lech < 0 else "THỪA"
            admin_users = TaiKhoan.objects.filter(is_staff=True, loai_tai_khoan='ADMIN')
            for admin in admin_users:
                ThongBao.objects.create(
                    nguoi_nhan=admin,
                    tieu_de=f"CẢNH BÁO TIỀN: Ca của {ca_hien_tai.nhan_vien.tai_khoan.username} chênh lệch {loai_chenh_lech}",
                    noi_dung=f"Ca làm việc kết thúc lúc {timezone.localtime(ca_hien_tai.thoi_gian_ket_thuc_thuc_te).strftime('%H:%M')} có chênh lệch {abs(chenh_lech):,.0f} VNĐ. Ghi chú: {ghi_chu}",
                    loai_canh_bao='TIEN',
                    link_xu_ly=reverse_lazy('dashboard_reports') 
                )
            
            # Gửi tín hiệu websocket để admin nhận thông báo real-time
            channel_layer = get_channel_layer()
            async_to_sync(channel_layer.group_send)(
                "dashboard_summary",
                {"type": "new_notification_signal"},
            )
        
        serializer = CaLamViecSerializer(ca_hien_tai)
        return Response(serializer.data, status=status.HTTP_200_OK)
# quanly/api_views.py

# ... (các imports và hàm helper giữ nguyên)

# quanly/api_views.py (Trong class TaoDonHangAPIView)
# quanly/api_views.py

# ... (các import khác giữ nguyên)

# <<< THAY THẾ TOÀN BỘ CLASS NÀY >>>
# quanly/api_views.py

# ... (các import và các class khác giữ nguyên)

# <<< THAY THẾ TOÀN BỘ CLASS NÀY BẰNG PHIÊN BẢN ĐÃ SỬA >>>
class TaoDonHangAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, format=None):
        # Đảm bảo import local được đặt đúng chỗ
        from dashboard.api_views import DashboardSummaryAPIView

        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        if not ca_hien_tai:
            return Response({'error': 'Không có ca làm việc đang hoạt động.'}, status=status.HTTP_400_BAD_REQUEST)

        items = request.data.get('items')
        loai_don_hang_request = request.data.get('loai_don_hang')
        phien_id = request.data.get('phien_id')
        ma_khuyen_mai = request.data.get('ma_khuyen_mai', None)

        if not items or not isinstance(items, list) or not loai_don_hang_request in [DonHangDichVu.LoaiDonHang.GHI_NO, DonHangDichVu.LoaiDonHang.BAN_LE]:
            return Response({'error': 'Dữ liệu gửi lên không hợp lệ (items/loai_don_hang).'}, status=status.HTTP_400_BAD_REQUEST)

        phien_su_dung = None
        if phien_id:
            try:
                phien_su_dung = PhienSuDung.objects.select_related('khach_hang__tai_khoan').get(pk=phien_id, trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA)
            except PhienSuDung.DoesNotExist:
                return Response({'error': 'Phiên sử dụng không tồn tại hoặc đã kết thúc.'}, status=status.HTTP_404_NOT_FOUND)
        
        is_paid = (loai_don_hang_request == DonHangDichVu.LoaiDonHang.BAN_LE) and not phien_su_dung
        final_loai_don_hang = DonHangDichVu.LoaiDonHang.GHI_NO if phien_su_dung else loai_don_hang_request

        # 1. TÍNH TOÁN NHU CẦU VÀ KIỂM TRA TỒN KHO
        item_ids = [item['id'] for item in items]
        menu_items_qs = MenuItem.objects.filter(id__in=item_ids).prefetch_related('dinh_luong__nguyen_lieu')
        menu_items_lookup = {item.id: item for item in menu_items_qs}

        required_inventory = {}
        for item_data in items:
            mon = menu_items_lookup.get(item_data.get('id'))
            if not mon: continue
            
            so_luong_ban = int(item_data.get('so_luong', 0))
            if so_luong_ban <= 0: continue
            
            for dinh_luong in mon.dinh_luong.all():
                nl_id = dinh_luong.nguyen_lieu.id
                so_luong_can = dinh_luong.so_luong_can * so_luong_ban
                required_inventory[nl_id] = required_inventory.get(nl_id, 0) + so_luong_can

        if required_inventory:
            nguyen_lieu_trong_kho = NguyenLieu.objects.filter(id__in=required_inventory.keys())
            nl_lookup = {nl.id: nl for nl in nguyen_lieu_trong_kho}
            
            for nl_id, quantity_needed in required_inventory.items():
                nguyen_lieu = nl_lookup.get(nl_id)
                if not nguyen_lieu or nguyen_lieu.so_luong_ton < quantity_needed:
                    ten_nl_het = nguyen_lieu.ten_nguyen_lieu if nguyen_lieu else f"ID {nl_id}"
                    transaction.set_rollback(True)
                    return Response(
                        {'error': f'Không đủ hàng trong kho: "{ten_nl_het}" đã hết hoặc không đủ số lượng.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

        # Xử lý khuyến mãi
        promotion_obj, tong_tien_goc, total_after_discount, applied_discount_amount, promo_message = \
            _validate_and_calculate_promotion(ma_khuyen_mai, items)
        
        if ma_khuyen_mai and not promotion_obj:
            return Response({'error': promo_message}, status=status.HTTP_400_BAD_REQUEST)
        
        # Tạo Chi Tiết Đơn Hàng
        chi_tiet_don_hang_list = []
        for item_data in items:
            mon = menu_items_lookup.get(item_data.get('id'))
            if not mon: continue
            so_luong_ban = int(item_data.get('so_luong', 0))
            if so_luong_ban > 0:
                thanh_tien = mon.don_gia * so_luong_ban
                chi_tiet_don_hang_list.append(
                    ChiTietDonHang(don_hang=None, mon=mon, so_luong=so_luong_ban, thanh_tien=thanh_tien)
                )

        if not chi_tiet_don_hang_list:
            return Response({'error': 'Không có sản phẩm hợp lệ trong đơn hàng.'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Tạo Đơn Hàng chính
        don_hang = DonHangDichVu.objects.create(
            ca_lam_viec=ca_hien_tai, phien_su_dung=phien_su_dung,
            loai_don_hang=final_loai_don_hang, da_thanh_toan=is_paid, 
            khuyen_mai=promotion_obj, tien_giam_gia=applied_discount_amount,
            tong_tien=Decimal('0.00')
        )
        
        for chi_tiet in chi_tiet_don_hang_list:
            chi_tiet.don_hang = don_hang
        ChiTietDonHang.objects.bulk_create(chi_tiet_don_hang_list)
        
        don_hang.calculate_total()
        final_order_amount = don_hang.tong_tien
        
        # ======================================================================
        # <<< START: LOGIC TRỪ KHO ĐÃ SỬA LẠI THỤT LỀ >>>
        # ======================================================================
        if required_inventory:
            for nl_id, quantity_to_deduct in required_inventory.items():
                NguyenLieu.objects.filter(pk=nl_id).update(
                    so_luong_ton=F('so_luong_ton') - quantity_to_deduct
                )
                # Đảm bảo các lệnh gọi này nằm BÊN TRONG vòng lặp for
                update_menu_item_availability_by_ingredient(nl_id)
                async_to_sync(create_inventory_notification_if_needed)(nl_id)
        # ======================================================================
        # <<< END: LOGIC TRỪ KHO ĐÃ SỬA LẠI THỤT LỀ >>>
        # ======================================================================

        # Xử lý giao dịch thanh toán
        if is_paid:
            GiaoDichTaiChinh.objects.create(
                ca_lam_viec=ca_hien_tai, don_hang_le=don_hang,
                loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE,
                so_tien=final_order_amount,
                ghi_chu=f"Thanh toán đơn hàng bán lẻ #{don_hang.id}"
            )
            CaLamViec.objects.filter(pk=ca_hien_tai.pk).update(
                 tong_doanh_thu_he_thong=F('tong_doanh_thu_he_thong') + final_order_amount
            )

        # Gửi WebSocket
        channel_layer = get_channel_layer()
        ten_nguon = f"{phien_su_dung.may.ten_may}" if phien_su_dung else "Khách lẻ (Mang về)"
        async_to_sync(channel_layer.group_send)(
            "dashboard_summary",
            {
                "type": "send_summary_update",
                "data": DashboardSummaryAPIView().calculate_summary(), # Gửi lại dữ liệu đầy đủ
            },
        )
        
        return Response({
            'success': 'Tạo đơn hàng thành công!', 
            'don_hang_id': don_hang.id,
            'tong_tien_goc': tong_tien_goc,
            'tien_giam_gia': applied_discount_amount,
            'tong_tien_cuoi': final_order_amount,
            'message': promo_message,
            'requires_manual_pay': not is_paid 
        }, status=status.HTTP_201_CREATED)

# ... (phần còn lại của file giữ nguyên)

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

        queryset = DonHangDichVu.objects.select_related(
            'phien_su_dung__may', # Đảm bảo có tên máy
            'khuyen_mai',
            'ca_lam_viec'
        ).prefetch_related(
            'chi_tiet__mon'
        ).filter(
            ca_lam_viec=ca_hien_tai,
            da_thanh_toan=False,
            phien_su_dung__isnull=False # <<< CHỈ LẤY CÁC ORDER GHI NỢ TỪ PHIÊN MÁY
        ).order_by('-id')
        
        return queryset


# quanly/api_views.py (Class ThanhToanNoDichVuAPIView đã sửa lỗi logic doanh thu)
class ThanhToanNoDichVuAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, pk, format=None):
        from dashboard.api_views import DashboardSummaryAPIView
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper
        ca_hien_tai = get_current_shift(nhan_vien) # Gọi Helper
        
        if not ca_hien_tai:
            return Response({'error': 'Không có ca làm việc đang hoạt động.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # 1. Lấy đơn hàng GHI_NO thuộc ca hiện tại
            don_hang = DonHangDichVu.objects.select_for_update().get(
                pk=pk,
                da_thanh_toan=False,
                ca_lam_viec=ca_hien_tai,
                loai_don_hang=DonHangDichVu.LoaiDonHang.GHI_NO
            )
        except DonHangDichVu.DoesNotExist:
            return Response({'error': 'Order không tồn tại, đã được thanh toán hoặc không thuộc ca hiện tại.'}, status=status.HTTP_404_NOT_FOUND)

        # --- Bắt đầu logic xử lý thành công ---
        
        thanh_tien_da_thu = don_hang.tong_tien
        
        # 1. TẠO GIAO DỊCH THANH TOÁN (Tiền mặt/Chuyển khoản)
        GiaoDichTaiChinh.objects.create(
            ca_lam_viec=ca_hien_tai,
            don_hang_le=don_hang,
            loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE,
            so_tien=thanh_tien_da_thu,
            ghi_chu=f"Thanh toán thủ công Order nợ #{don_hang.id} (Tiền mặt/CK)"
        )

        # 3. CẬP NHẬT TRẠNG THÁI ORDER
        don_hang.da_thanh_toan = True
        don_hang.save(update_fields=['da_thanh_toan'])
        
        
        CaLamViec.objects.filter(pk=ca_hien_tai.pk).update(
    # 👇 Sửa chữ 'thuc' thành 'thong' bên trong F(...)
    tong_doanh_thu_he_thong=F('tong_doanh_thu_he_thong') + thanh_tien_da_thu
)
        
        # 4. GỬI TÍN HIỆU WEBSOCKET
        channel_layer = get_channel_layer()
        new_summary_data = DashboardSummaryAPIView().calculate_summary() 
        async_to_sync(channel_layer.group_send)(
            "dashboard_summary",
            {"type": "send_summary_update", "data": new_summary_data},
        )

        return Response({'success': f'Đã xác nhận thanh toán {thanh_tien_da_thu:,.0f} VNĐ cho Order #{don_hang.id}'})


class KetThucPhienAPIView(APIView):
    """
    POST /api/phien/<pk>/ket-thuc/
    Sửa lỗi NameError bằng cách thêm import.
    """
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]

    @transaction.atomic # Giữ transaction để đảm bảo an toàn dữ liệu
    def post(self, request, pk, format=None): # Đổi phien_id thành pk cho nhất quán
        # 👇 THÊM DÒNG IMPORT NÀY VÀO ĐÂY
        from dashboard.api_views import DashboardSummaryAPIView
        
        nhan_vien = get_nhan_vien_object(request)
        ca_hien_tai = get_current_shift(nhan_vien)
        if not ca_hien_tai:
            return Response({"error": "Nhân viên phải bắt đầu ca để thực hiện thao tác này."}, status=status.HTTP_400_BAD_REQUEST)

        phien = get_object_or_404(PhienSuDung.objects.select_for_update(), pk=pk)

        if phien.trang_thai == PhienSuDung.TrangThai.DA_KET_THUC:
            return Response({"message": "Phiên này đã được kết thúc trước đó."}, status=status.HTTP_OK)

        # --- TÍNH TOÁN TIỀN ---
        phien.thoi_gian_ket_thuc = timezone.now()
        duration_seconds = (phien.thoi_gian_ket_thuc - phien.thoi_gian_bat_dau).total_seconds()
        duration_hours = Decimal(duration_seconds) / Decimal(3600)
        
        tien_gio = duration_hours * phien.may.loai_may.don_gia_gio
        
        don_hang_chua_tt = phien.cac_don_hang.filter(da_thanh_toan=False)
        tien_dich_vu = don_hang_chua_tt.aggregate(total=Sum('tong_tien'))['total'] or Decimal('0.00')
        tong_tien_giam_gia = don_hang_chua_tt.aggregate(total=Sum('tien_giam_gia'))['total'] or Decimal('0.00')
        
        tong_cong = tien_gio + tien_dich_vu

        # --- TẠO HÓA ĐƠN ---
        hoa_don = HoaDon.objects.create(
            phien_su_dung=phien,
            ca_lam_viec=ca_hien_tai,
            tong_tien_gio=tien_gio,
            tong_tien_dich_vu=tien_dich_vu,
            tien_giam_gia=tong_tien_giam_gia,
            tong_cong=tong_cong,
            da_thanh_toan=True 
        )

        # --- XỬ LÝ THANH TOÁN & GHI NHẬN GIAO DỊCH ---
        khach_hang = phien.khach_hang
        if khach_hang:
            KhachHang.objects.filter(pk=khach_hang.pk).update(so_du=F('so_du') - tong_cong)
            GiaoDichTaiChinh.objects.create(
                ca_lam_viec=ca_hien_tai, hoa_don=hoa_don, khach_hang=khach_hang,
                loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_TK,
                so_tien=tong_cong
            )
        else: # Khách vãng lai
            GiaoDichTaiChinh.objects.create(
                ca_lam_viec=ca_hien_tai, hoa_don=hoa_don,
                loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_HOA_DON,
                so_tien=tong_cong
            )
        
        # Cập nhật doanh thu cho ca
        CaLamViec.objects.filter(pk=ca_hien_tai.pk).update(
            tong_doanh_thu_he_thong=F('tong_doanh_thu_he_thong') + tong_cong
        )
            
        # --- CẬP NHẬT TRẠNG THÁI ---
        don_hang_chua_tt.update(da_thanh_toan=True)
        phien.may.trang_thai = May.TrangThai.TRONG
        phien.may.save(update_fields=["trang_thai"])
        phien.trang_thai = PhienSuDung.TrangThai.DA_KET_THUC
        phien.save(update_fields=["thoi_gian_ket_thuc", "trang_thai"])

        # --- GỬI WEBSOCKET ---
        channel_layer = get_channel_layer()
        # Gửi tín hiệu khóa cho máy trạm
        async_to_sync(channel_layer.group_send)(
            f"machine_{phien.may.id}",
            {"type": "machine_signal", "data": {"action": "LOCK", "reason": "Phiên đã kết thúc bởi nhân viên."}}
        )

        # Gửi tín hiệu cập nhật cho dashboard
        new_summary = DashboardSummaryAPIView().calculate_summary()
        async_to_sync(channel_layer.group_send)(
            "dashboard_summary",
            {"type": "send_summary_update", "data": new_summary},
        )

        return Response({
            "message": "Đã tính tiền và kết thúc phiên thành công.",
            "hoa_don": {
                "tong_tien_gio": tien_gio,
                "tong_tien_dich_vu": tien_dich_vu,
                "tien_giam_gia": tong_tien_giam_gia,
                "tong_tien": tong_cong
            }
        }, status=status.HTTP_200_OK)
class DanhSachNguyenLieuAPIView(generics.ListAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = NguyenLieuSerializer
    queryset = NguyenLieu.objects.all().order_by('ten_nguyen_lieu')

# quanly/api_views.py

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
            so_luong_hong = float(request.data.get('so_luong', 0))
            ly_do = request.data.get('ly_do', '')
            if so_luong_hong <= 0 or not ly_do:
                return Response({'error': 'Số lượng và lý do không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)
        except (ValueError, TypeError):
            return Response({'error': 'Số lượng không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        NguyenLieu.objects.filter(pk=pk).update(so_luong_ton=F('so_luong_ton') - so_luong_hong)
        LichSuThayDoiKho.objects.create(
            ca_lam_viec=ca_hien_tai, nhan_vien=nhan_vien,
            nguyen_lieu=nguyen_lieu, so_luong_thay_doi=-so_luong_hong,
            loai_thay_doi=LichSuThayDoiKho.LoaiThayDoi.HUY_HANG,
            ly_do=ly_do
        )

        update_menu_item_availability_by_ingredient(nguyen_lieu.pk) # <<< GỌI HÀM MỚI Ở ĐÂY
        async_to_sync(create_inventory_notification_if_needed)(nguyen_lieu.pk) 

        nguyen_lieu.refresh_from_db()
        return Response(NguyenLieuSerializer(nguyen_lieu).data)
class KiemKeCuoiCaAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, format=None):
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper
        ca_hien_tai = get_current_shift(nhan_vien) # Gọi Helper
        # ... (Phần còn lại của hàm) ...
        if not ca_hien_tai:
            return Response({'error': 'Không có ca làm việc nào đang diễn ra.'}, status=status.HTTP_400_BAD_REQUEST)

        if PhieuKiemKe.objects.filter(ca_lam_viec=ca_hien_tai).exists():
            return Response({'error': 'Ca làm việc này đã được kiểm kê.'}, status=status.HTTP_400_BAD_REQUEST)

        items_data = request.data.get('items', [])
        if not items_data:
            return Response({'error': 'Không có dữ liệu kiểm kê được gửi.'}, status=status.HTTP_400_BAD_REQUEST)

        phieu = PhieuKiemKe.objects.create(ca_lam_viec=ca_hien_tai, nhan_vien=nhan_vien, da_xac_nhan=False)
        nguyen_lieu_ids = [item['nguyen_lieu_id'] for item in items_data]
        danh_sach_nguyen_lieu = NguyenLieu.objects.in_bulk(nguyen_lieu_ids)
        chi_tiet_list = []

        for item_data in items_data:
            nguyen_lieu = danh_sach_nguyen_lieu.get(item_data['nguyen_lieu_id'])
            if not nguyen_lieu: continue

            ton_he_thong = float(nguyen_lieu.so_luong_ton)
            ton_thuc_te = float(item_data.get('ton_thuc_te', 0))
            chenh_lech = ton_thuc_te - ton_he_thong
            chi_tiet_list.append(ChiTietKiemKe(
                phieu_kiem_ke=phieu, nguyen_lieu=nguyen_lieu,
                ton_he_thong=ton_he_thong, ton_thuc_te=ton_thuc_te, chenh_lech=chenh_lech
            ))

        ChiTietKiemKe.objects.bulk_create(chi_tiet_list)
        return Response({'success': 'Đã gửi báo cáo kiểm kê thành công. Chờ quản lý xác nhận.'}, status=status.HTTP_201_CREATED)

class KhachHangListCreateAPIView(generics.ListCreateAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get(self, request, format=None):
        # ... (Sử dụng hàm helper) ...
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper (chỉ để đảm bảo quyền)
        khach_hangs = KhachHang.objects.select_related('tai_khoan').all().order_by('tai_khoan__username')
        serializer = KhachHangSerializer(khach_hangs, many=True)
        return Response(serializer.data)

    @transaction.atomic
    def post(self, request, format=None):
        # ... (Sử dụng hàm helper) ...
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper (chỉ để đảm bảo quyền)
        serializer = TaoKhachHangSerializer(data=request.data)
        # ... (Phần còn lại của hàm) ...
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            new_user = TaiKhoan.objects.create_user(username=data['username'], password=data['password'])
            new_khach_hang = KhachHang.objects.create(tai_khoan=new_user)
        except (IntegrityError, ValidationError) as e:
            return Response({'error': f'Lỗi khi tạo tài khoản: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            print(f"Lỗi không xác định khi tạo khách hàng: {e}")
            return Response({'error': 'Đã có lỗi xảy ra ở phía máy chủ.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        response_serializer = KhachHangSerializer(new_khach_hang)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)

class KhachHangDetailAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get_object(self, pk):
        try: return KhachHang.objects.get(pk=pk)
        except KhachHang.DoesNotExist: raise Http404

    def patch(self, request, pk, format=None):
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper (chỉ để đảm bảo quyền)
        khach_hang = self.get_object(pk)
        # ... (Phần còn lại của hàm) ...
        serializer = DoiMatKhauSerializer(data=request.data)
        if serializer.is_valid():
            user = khach_hang.tai_khoan
            user.set_password(serializer.validated_data['new_password'])
            user.save(update_fields=['password'])
            return Response({'success': 'Đổi mật khẩu thành công.'})
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk, format=None):
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper (chỉ để đảm bảo quyền)
        khach_hang = self.get_object(pk)
        khach_hang.tai_khoan.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class NapTienAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    @transaction.atomic
    def post(self, request, pk, format=None):
        from dashboard.api_views import DashboardSummaryAPIView
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper
        ca_hien_tai = get_current_shift(nhan_vien) # Gọi Helper
        
        if not ca_hien_tai:
            return Response({'error': 'Bạn phải bắt đầu ca làm việc.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            khach_hang = KhachHang.objects.get(pk=pk)
        except KhachHang.DoesNotExist:
            return Response({'error': 'Khách hàng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

        try:
            so_tien_nap_goc = Decimal(request.data.get('so_tien', '0'))
            if so_tien_nap_goc <= 0:
                return Response({'error': 'Số tiền nạp phải lớn hơn 0.'}, status=status.HTTP_400_BAD_REQUEST)
        except (InvalidOperation, ValueError):
            return Response({'error': 'Số tiền không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        ma_khuyen_mai = request.data.get('ma_khuyen_mai', None)

        bonus_amount = Decimal('0.00')
        promo_message = "Không có khuyến mãi được áp dụng."
        promotion_obj = None

        if ma_khuyen_mai:
            # Gọi hàm helper mới để xử lý khuyến mãi nạp tiền, nhận thêm promotion_obj
            bonus_amount, promo_message, promotion_obj = _validate_and_apply_topup_promotion(ma_khuyen_mai, so_tien_nap_goc, khach_hang)
            
            if bonus_amount == Decimal('0.00') and "thành công" not in promo_message: # Nếu không có bonus và có lỗi cụ thể
                return Response({'error': promo_message}, status=status.HTTP_400_BAD_REQUEST)

        # Cập nhật số dư gốc
        KhachHang.objects.filter(pk=pk).update(so_du=F('so_du') + so_tien_nap_goc + bonus_amount)
        
        # Ghi nhận giao dịch nạp tiền gốc
        GiaoDichTaiChinh.objects.create(
            ca_lam_viec=ca_hien_tai,
            khach_hang=khach_hang,
            loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.NAP_TIEN,
            so_tien=so_tien_nap_goc,
            ghi_chu=f"Nạp tiền gốc: {so_tien_nap_goc:,.0f} VNĐ"
        )
        
        # Ghi nhận giao dịch bonus (nếu có)
        if bonus_amount > 0:
            GiaoDichTaiChinh.objects.create(
                ca_lam_viec=ca_hien_tai,
                khach_hang=khach_hang,
                loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.ADMIN_ADJUST, 
                so_tien=bonus_amount,
                ghi_chu=f"Bonus từ khuyến mãi '{ma_khuyen_mai}' (ID: {promotion_obj.id if promotion_obj else 'N/A'}): {bonus_amount:,.0f} VNĐ"
            )
            # Ghi lại lượt sử dụng khuyến mãi (chỉ khi có promotion_obj hợp lệ)
            if promotion_obj:
                KhuyenMaiSuDung.objects.create(khuyen_mai=promotion_obj, khach_hang=khach_hang)

        # Logic WebSockets (giữ nguyên)
        channel_layer = get_channel_layer()
        new_summary_data = DashboardSummaryAPIView().calculate_summary() 

        async_to_sync(channel_layer.group_send)(
            "dashboard_summary",
            {"type": "send_summary_update", "data": new_summary_data},
        )

        khach_hang.refresh_from_db()
        return Response({
            'success': f"Nạp {so_tien_nap_goc:,.0f} VNĐ thành công. " + (f"Bạn nhận thêm {bonus_amount:,.0f} VNĐ bonus!" if bonus_amount > 0 else ""),
            'new_balance': khach_hang.so_du,
            'amount_deposited': so_tien_nap_goc,
            'bonus_amount': bonus_amount,
            'promo_message': promo_message
        })


class LichSuCaAPIView(generics.ListAPIView): # FIX: Đã sửa từ APIView, generics.ListAPIView
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = CaLamViecSerializer

    def get_queryset(self):
        # ... (Sử dụng hàm helper) ...
        nhan_vien = get_nhan_vien_object(self.request) # Gọi Helper
        queryset = CaLamViec.objects.filter(
            trang_thai=CaLamViec.TrangThai.DA_KET_THUC,
            nhan_vien=nhan_vien
        ).select_related('nhan_vien__tai_khoan', 'loai_ca').order_by('-thoi_gian_ket_thuc_thuc_te')
        # ... (Phần còn lại của hàm) ...

        start_date_str = self.request.query_params.get('start_date')
        end_date_str = self.request.query_params.get('end_date')

        if start_date_str:
            queryset = queryset.filter(ngay_lam_viec__gte=start_date_str)
        if end_date_str:
            queryset = queryset.filter(ngay_lam_viec__lte=end_date_str)

        return queryset

class TongQuanDoanhThuAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get(self, request, *args, **kwargs):
        # ... (Sử dụng hàm helper) ...
        nhan_vien = get_nhan_vien_object(request) # Gọi Helper
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=6)
        # ... (Phần còn lại của hàm) ...
        
        cac_ca_cua_nv = CaLamViec.objects.filter(nhan_vien=nhan_vien, ngay_lam_viec__range=[start_date, end_date])
        
        doanh_thu_theo_ngay = GiaoDichTaiChinh.objects.filter(
            ca_lam_viec__in=cac_ca_cua_nv,
            loai_giao_dich__in=[
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_HOA_DON,
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE,
                GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_TK
            ]
        ).values('thoi_gian_giao_dich__date').annotate(total=Sum('so_tien')).order_by('thoi_gian_giao_dich__date')
        
        top_mon_an = ChiTietDonHang.objects.filter(
            don_hang__ca_lam_viec__in=cac_ca_cua_nv
        ).values('mon__ten_mon').annotate(total_sold=Sum('so_luong')).order_by('-total_sold')[:5]

        giao_dichs = GiaoDichTaiChinh.objects.filter(ca_lam_viec__in=cac_ca_cua_nv)
        tong_doanh_thu = giao_dichs.filter(loai_giao_dich__in=[
            GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_HOA_DON,
            GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_ORDER_LE
        ]).aggregate(total=Sum('so_tien'))['total'] or 0
        so_hoa_don = HoaDon.objects.filter(ca_lam_viec__in=cac_ca_cua_nv).count()
        
        data = {
            'summary': {
                'tong_doanh_thu': tong_doanh_thu,
                'so_hoa_don': so_hoa_don,
                'doanh_thu_trung_binh': tong_doanh_thu / so_hoa_don if so_hoa_don > 0 else 0
            },
            # Cần convert date objects to string
            'doanh_thu_theo_ngay': [{'ngay': entry['thoi_gian_giao_dich__date'].strftime('%Y-%m-%d'), 'total': entry['total']} for entry in doanh_thu_theo_ngay],
            'top_mon_an': list(top_mon_an)
        }
        return Response(data)

class ChiTietCaAPIView(generics.RetrieveAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = ChiTietCaLamViecSerializer
    lookup_field = 'pk'
    
    def get_queryset(self):
        # ... (Sử dụng hàm helper) ...
        nhan_vien = get_nhan_vien_object(self.request) # Gọi Helper
        return CaLamViec.objects.filter(trang_thai=CaLamViec.TrangThai.DA_KET_THUC, nhan_vien=nhan_vien)

class XuatBaoCaoChiTietCaAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    
    def get(self, request, pk, *args, **kwargs):
        nhan_vien = get_nhan_vien_object(request)
        try:
            ca = CaLamViec.objects.get(pk=pk, nhan_vien=nhan_vien)
        except CaLamViec.DoesNotExist:
            return HttpResponse("Không tìm thấy ca.", status=404)
        
        serializer = ChiTietCaLamViecSerializer(ca)
        data = serializer.data
        
        wb = Workbook()
        ws = wb.active
        ws.title = f"Ca_{ca.id}"
        
        # Style cơ bản
        bold_font = Font(bold=True)
        center_align = Alignment(horizontal='center')
        
        # Header
        ws.merge_cells('A1:D1')
        ws['A1'] = f"BÁO CÁO CHI TIẾT CA LÀM VIỆC #{ca.id}"
        ws['A1'].font = Font(size=14, bold=True)
        ws['A1'].alignment = center_align

        # Thông tin chung
        info = [
            ["Ngày làm việc:", data['ngay_lam_viec']],
            ["Nhân viên:", data['nhan_vien']],
            ["Ca:", data['loai_ca']],
            ["Tiền mặt đầu ca:", data['tien_mat_ban_dau']],
            ["Tiền mặt cuối ca (NV nhập):", data['tien_mat_cuoi_ca']],
            ["Tổng doanh thu hệ thống:", data['tong_doanh_thu_he_thong']],
            ["Chênh lệch:", data['chenh_lech']],
            ["Tổng tiền chi:", data.get('tong_tien_chi', 0)],
            ["Ghi chú:", data.get('ghi_chu_ca', '')]
        ]
        for row in info:
            ws.append(row)

        ws.append([]) # Dòng trống
        ws.append(["CHI TIẾT DỊCH VỤ ĐÃ BÁN"])
        ws.append(["Tên món", "Số lượng", "Doanh thu"])
        
        for item in data['chi_tiet_dich_vu']:
            ws.append([item['mon__ten_mon'], item['so_luong_ban'], item['doanh_thu']])

        response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="BaoCaoCa_{ca.id}.xlsx"'
        wb.save(response)
        return response
        # <<< THÊM MỘT API VIEW ĐỂ KIỂM TRA MÃ KHUYẾN MÃI TỪ FRONTEND MÀ KHÔNG TẠO ĐƠN HÀNG >>>
class CheckPromotionAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]

    def post(self, request, format=None):
        ma_khuyen_mai = request.data.get('ma_khuyen_mai')
        items = request.data.get('items') # Cần biết các món hàng để tính toán

        if not items or not isinstance(items, list):
            return Response({'error': 'Dữ liệu sản phẩm không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

        # CHỈ GỌI HÀM KIỂM TRA KHUYẾN MÃI DỊCH VỤ
        promotion_obj, total_before_discount, total_after_discount, applied_discount_amount, promo_message = \
            _validate_and_calculate_promotion(ma_khuyen_mai, items)
        
        if not promotion_obj:
            return Response({'error': promo_message}, status=status.HTTP_400_BAD_REQUEST)
        
        return Response({
            'success': promo_message,
            'ma_khuyen_mai': promotion_obj.ma_khuyen_mai,
            'total_before_discount': total_before_discount,
            'total_after_discount': total_after_discount,
            'applied_discount_amount': applied_discount_amount,
            'mo_ta': promotion_obj.mo_ta
        })

# <<< THÊM API VIEW ĐỂ KIỂM TRA KHUYẾN MÃI NẠP TIỀN TỪ FRONTEND (KHÔNG THỰC HIỆN NẠP) >>>
class CheckTopupPromotionAPIView(APIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]

    def post(self, request, pk, format=None): # pk là ID của khách hàng
        ma_khuyen_mai = request.data.get('ma_khuyen_mai')
        so_tien_nap_goc_str = request.data.get('so_tien') # Số tiền dự kiến nạp
        
        try:
            khach_hang = KhachHang.objects.get(pk=pk)
            so_tien_nap_goc = Decimal(so_tien_nap_goc_str)
            if so_tien_nap_goc <= 0:
                raise ValueError("Số tiền nạp phải lớn hơn 0.")
        except KhachHang.DoesNotExist:
            return Response({'error': 'Khách hàng không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)
        except (InvalidOperation, ValueError) as e:
            return Response({'error': f'Dữ liệu số tiền không hợp lệ: {e}'}, status=status.HTTP_400_BAD_REQUEST)

        bonus_amount, promo_message = _validate_and_apply_topup_promotion(ma_khuyen_mai, so_tien_nap_goc, khach_hang)
        
        if bonus_amount == Decimal('0.00') and "thành công" not in promo_message: # Nếu không có bonus và có lỗi cụ thể
            return Response({'error': promo_message}, status=status.HTTP_400_BAD_REQUEST)
        
        return Response({
            'success': promo_message,
            'original_amount': so_tien_nap_goc,
            'bonus_amount': bonus_amount,
            'total_after_bonus': so_tien_nap_goc + bonus_amount,
            'ma_khuyen_mai': ma_khuyen_mai
        })
# <<< KẾT THÚC THÊM API VIEW MỚI >>>
class NhanVienNoDichVuListAPIView(generics.ListAPIView):
    authentication_classes = [SessionAuthentication, BasicAuthentication]
    permission_classes = [IsNhanVien]
    serializer_class = DonHangDichVuSerializer

    def get_queryset(self):
        nhan_vien = get_nhan_vien_object(self.request)
        ca_hien_tai = get_current_shift(nhan_vien)
        if not ca_hien_tai:
            return DonHangDichVu.objects.none()
        return DonHangDichVu.objects.filter(
            ca_lam_viec=ca_hien_tai,
            da_thanh_toan=False
        ).select_related('phien_su_dung__may', 'khuyen_mai')

# quanly/api_views.py

# File: quanly/api_views.py
class ClientLoginAPIView(APIView):
    """
    API để khách hàng tự đăng nhập tại máy trạm.
    """
    permission_classes = [AllowAny] # Cho phép truy cập từ màn hình khóa

    @transaction.atomic
    def post(self, request, pk, format=None): # pk là ID của máy
        username = request.data.get('username')
        password = request.data.get('password')
        
        # 1. Xác thực tài khoản
        user = authenticate(username=username, password=password)
        if not user:
            return Response({'error': 'Tên đăng nhập hoặc mật khẩu không đúng.'}, status=status.HTTP_400_BAD_REQUEST)
        
        # 2. Kiểm tra có phải Khách hàng không
        if not hasattr(user, 'khachhang'):
            return Response({'error': 'Tài khoản này không phải là tài khoản hội viên.'}, status=status.HTTP_400_BAD_REQUEST)
        
        khach_hang = user.khachhang
        
        # 3. KIỂM TRA TRÙNG LẶP: Khách hàng có đang chơi ở máy khác không?
        phien_dang_chay_cua_khach = PhienSuDung.objects.filter(
            khach_hang=khach_hang,
            trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA
        ).select_related('may').first()
        
        if phien_dang_chay_cua_khach:
            ten_may_dang_dung = phien_dang_chay_cua_khach.may.ten_may
            return Response(
                {'error': f'Tài khoản này đang được sử dụng tại máy {ten_may_dang_dung}.'}, 
                status=status.HTTP_400_BAD_REQUEST
            )

        # 4. Kiểm tra trạng thái Máy và Số dư
        try:
            may = May.objects.select_for_update().get(pk=pk)
        except May.DoesNotExist:
            return Response({'error': 'Máy không tồn tại.'}, status=status.HTTP_404_NOT_FOUND)

        if may.trang_thai != May.TrangThai.TRONG:
            return Response({'error': 'Máy này đang được sử dụng hoặc bị hỏng.'}, status=status.HTTP_400_BAD_REQUEST)

        if khach_hang.so_du <= 0:
            return Response({'error': 'Tài khoản đã hết tiền. Vui lòng nạp thêm.'}, status=status.HTTP_400_BAD_REQUEST)

        # 5. Kiểm tra Ca làm việc
        current_shift = CaLamViec.objects.filter(trang_thai=CaLamViec.TrangThai.DANG_DIEN_RA).first()
        if not current_shift:
             return Response({'error': 'Phòng máy chưa bắt đầu ca làm việc. Vui lòng báo nhân viên.'}, status=status.HTTP_400_BAD_REQUEST)

        # 6. Lấy nhân viên mặc định (người chịu trách nhiệm hệ thống)
        nhan_vien_auto = NhanVien.objects.first() 
        if not nhan_vien_auto:
             return Response({'error': 'Lỗi hệ thống: Chưa cấu hình nhân viên quản trị.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # 7. TẠO PHIÊN SỬ DỤNG
        phien_moi = PhienSuDung.objects.create(
            may=may,
            nhan_vien_mo_phien=nhan_vien_auto,
            ca_lam_viec=current_shift,
            khach_hang=khach_hang,
            hinh_thuc=PhienSuDung.HinhThuc.TRA_TRUOC # Khách tự đăng nhập luôn là trả trước
        )

        # 8. Cập nhật trạng thái máy
        may.trang_thai = May.TrangThai.DANG_SU_DUNG
        may.save()

        # 9. CẬP NHẬT DASHBOARD ADMIN (Fix Circular Import)
        try:
            from dashboard.api_views import DashboardSummaryAPIView
            channel_layer = get_channel_layer()
            # Gọi hàm tính toán số liệu mới
            summary_data = DashboardSummaryAPIView().calculate_summary() 

            async_to_sync(channel_layer.group_send)(
                "dashboard_summary",
                {"type": "send_summary_update", "data": summary_data},
            )
        except Exception as e:
            print(f"Lỗi gửi tin nhắn Dashboard: {e}")

        # 10. GỬI TÍN HIỆU MỞ KHÓA CHO MÁY TRẠM
        async_to_sync(channel_layer.group_send)(
            f"machine_{may.id}", 
            {
                "type": "machine_signal",
                "data": {
                    "action": "UNLOCK",
                    "customer": khach_hang.username,
                    "phien_id": phien_moi.id,
                    "start_time": str(timezone.now())
                }
            }
        )

        return Response({
            'success': 'Đăng nhập thành công!', 
            'phien_id': phien_moi.id,
            'username': khach_hang.username
        }, status=status.HTTP_200_OK)
class ClientLogoutAPIView(APIView):
    """
    API để máy trạm tự yêu cầu kết thúc phiên (Đăng xuất / Trả máy).
    """
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request, pk, format=None): # pk là ID máy
        from dashboard.api_views import DashboardSummaryAPIView
        try:
            # 1. Tìm máy và phiên đang chạy
            may = May.objects.select_for_update().get(pk=pk)
            phien = PhienSuDung.objects.select_for_update().filter(
                may=may, 
                trang_thai=PhienSuDung.TrangThai.DANG_DIEN_RA
            ).first()

            if not phien:
                return Response({'error': 'Máy này không có phiên nào đang hoạt động.'}, status=status.HTTP_400_BAD_REQUEST)

            # 2. Tính toán tiền nong (Giống hệt logic kết thúc phiên của Admin)
            phien.thoi_gian_ket_thuc = timezone.now()
            duration_seconds = (phien.thoi_gian_ket_thuc - phien.thoi_gian_bat_dau).total_seconds()
            duration_hours = Decimal(duration_seconds) / Decimal(3600)
            
            tien_gio = duration_hours * may.loai_may.don_gia_gio
            
            don_hang_chua_tt = phien.cac_don_hang.filter(da_thanh_toan=False)
            tien_dich_vu = don_hang_chua_tt.aggregate(total=Sum('tong_tien'))['total'] or Decimal('0.00')
            tong_tien_giam_gia = don_hang_chua_tt.aggregate(total=Sum('tien_giam_gia'))['total'] or Decimal('0.00')
            
            tong_cong = tien_gio + tien_dich_vu

            # 3. Tạo Hóa Đơn
            # Lấy ca hiện tại (nếu có), nếu không thì để null (tránh lỗi)
            ca_hien_tai = CaLamViec.objects.filter(trang_thai=CaLamViec.TrangThai.DANG_DIEN_RA).first()

            hoa_don = HoaDon.objects.create(
                phien_su_dung=phien,
                ca_lam_viec=ca_hien_tai, # Có thể null nếu hệ thống auto
                tong_tien_gio=tien_gio,
                tong_tien_dich_vu=tien_dich_vu,
                tien_giam_gia=tong_tien_giam_gia,
                tong_cong=tong_cong,
                da_thanh_toan=True # Giả định là kết thúc phiên là chốt sổ luôn
            )

            # 4. Xử lý trừ tiền (Nếu là Hội viên)
            khach_hang = phien.khach_hang
            if khach_hang:
                # Trừ tiền trong tài khoản
                KhachHang.objects.filter(pk=khach_hang.pk).update(so_du=F('so_du') - tong_cong)
                
                # Tạo giao dịch trừ tiền
                if ca_hien_tai:
                    GiaoDichTaiChinh.objects.create(
                        ca_lam_viec=ca_hien_tai, hoa_don=hoa_don, khach_hang=khach_hang,
                        loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_TK,
                        so_tien=tong_cong
                    )
            else:
                # Nếu là khách vãng lai -> Tạo giao dịch tiền mặt (Admin sẽ thu sau)
                if ca_hien_tai:
                    GiaoDichTaiChinh.objects.create(
                        ca_lam_viec=ca_hien_tai, hoa_don=hoa_don,
                        loai_giao_dich=GiaoDichTaiChinh.LoaiGiaoDich.THANH_TOAN_HOA_DON,
                        so_tien=tong_cong
                    )

            # 5. Cập nhật trạng thái
            don_hang_chua_tt.update(da_thanh_toan=True)
            may.trang_thai = May.TrangThai.TRONG
            may.save()
            phien.trang_thai = PhienSuDung.TrangThai.DA_KET_THUC
            phien.save()

            # 6. Gửi WebSocket
            channel_layer = get_channel_layer()
            
            # Báo Admin cập nhật dashboard
            new_summary_data = DashboardSummaryAPIView().calculate_summary() 
            async_to_sync(channel_layer.group_send)(
                "dashboard_summary",
                {"type": "send_summary_update", "data": new_summary_data},
            )

            # Báo Máy trạm khóa màn hình
            async_to_sync(channel_layer.group_send)(
                f"machine_{may.id}",
                {
                    "type": "machine_signal",
                    "data": {"action": "LOCK", "reason": "Đã đăng xuất thành công."}
                }
            )

            return Response({'success': 'Đăng xuất thành công.'})

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
 
class ChatHistoryAPIView(generics.ListAPIView):
    """API lấy lịch sử chat của một máy cụ thể."""
    serializer_class = TinNhanSerializer # <<< SỬA LẠI THÀNH TinNhanSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        may_id = self.kwargs['pk']
        from .models import TinNhan
        return TinNhan.objects.filter(may_id=may_id).order_by('thoi_gian')