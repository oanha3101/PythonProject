import json
from datetime import timedelta
from django.utils import timezone
from channels.generic.websocket import AsyncWebsocketConsumer
from asgiref.sync import sync_to_async
from django.db.models import Sum, F

class DashboardConsumer(AsyncWebsocketConsumer):
    
    async def connect(self):
        user = self.scope.get('user')
        if user is None or not user.is_authenticated or not user.is_staff:
            await self.close()
            return

        self.group_name = 'dashboard_summary' 
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        data = await self.get_summary_data()
        await self.send(text_data=json.dumps({'type': 'initial_summary', 'data': data}))

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def send_summary_update(self, event):
        await self.send(text_data=json.dumps({'type': 'summary_update', 'data': event['data']}))

    @sync_to_async
    def get_summary_data(self):
        default_data = {
            'summary_today': {'doanh_thu': 0, 'so_may_dang_chay': 0, 'tong_so_may': 0, 'kiem_ke_cho_xu_ly': 0},
            'inventory_warnings': [],
            'revenue_chart': {'labels': [], 'data': []},
            'top_products_chart': {'labels': [], 'data': []},
            'category_chart': {'labels': [], 'data': []}
        }

        try:
            from quanly.models import CaLamViec, ChiTietDonHang, May, NguyenLieu, PhieuKiemKe

            today = timezone.now().date()
            seven_days_ago = today - timedelta(days=6) # Lấy mốc 7 ngày trước
            
            # 1. TÍNH TOÁN TỔNG QUAN (Vẫn giữ HÔM NAY để check chỉ số tức thời)
            doanh_thu = CaLamViec.objects.filter(ngay_lam_viec=today).aggregate(Sum('tong_doanh_thu_he_thong'))['tong_doanh_thu_he_thong__sum'] or 0
            may_dang_chay = May.objects.filter(trang_thai='DANG_SU_DUNG').count()
            tong_so_may = May.objects.count()
            
            # Kho
            low_stock = NguyenLieu.objects.filter(so_luong_ton__lte=10)[:5]
            inventory_warnings = [{'ten': i.ten_nguyen_lieu, 'ton_kho': i.so_luong_ton, 'don_vi': i.don_vi_tinh} for i in low_stock]
            kiem_ke_cho = PhieuKiemKe.objects.filter(da_xac_nhan=False).count()

            # 2. BIỂU ĐỒ DOANH THU (7 NGÀY)
            days = []
            rev_data = []
            for i in range(6, -1, -1):
                d = today - timedelta(days=i)
                val = CaLamViec.objects.filter(ngay_lam_viec=d).aggregate(Sum('tong_doanh_thu_he_thong'))['tong_doanh_thu_he_thong__sum'] or 0
                days.append(d.strftime('%d/%m'))
                rev_data.append(float(val))

            # 3. TOP MÓN (7 NGÀY GẦN NHẤT)
            # Sửa: Lọc theo ngày làm việc >= 7 ngày trước
            top_items = ChiTietDonHang.objects.filter(
                don_hang__ca_lam_viec__ngay_lam_viec__gte=seven_days_ago, 
                don_hang__ca_lam_viec__ngay_lam_viec__lte=today,
                don_hang__da_thanh_toan=True
            ).values('mon__ten_mon').annotate(qty=Sum('so_luong')).order_by('-qty')[:5]
            
            top_labels = [x['mon__ten_mon'] for x in top_items]
            top_data = [x['qty'] for x in top_items]

            # 4. DANH MỤC (7 NGÀY GẦN NHẤT)
            # Sửa: Lọc theo ngày làm việc >= 7 ngày trước
            cat_items = ChiTietDonHang.objects.filter(
                don_hang__ca_lam_viec__ngay_lam_viec__gte=seven_days_ago,
                don_hang__ca_lam_viec__ngay_lam_viec__lte=today,
                don_hang__da_thanh_toan=True
            ).values('mon__danh_muc__ten_danh_muc').annotate(rev=Sum(F('so_luong') * F('thanh_tien'))).order_by('-rev')

            cat_labels = [x.get('mon__danh_muc__ten_danh_muc') or 'Tiền giờ' for x in cat_items]
            cat_data = [float(x['rev']) for x in cat_items]

            return {
                'summary_today': {
                    'doanh_thu': doanh_thu,
                    'so_may_dang_chay': may_dang_chay,
                    'tong_so_may': tong_so_may,
                    'kiem_ke_cho_xu_ly': kiem_ke_cho
                },
                'inventory_warnings': inventory_warnings,
                'revenue_chart': {'labels': days, 'data': rev_data},
                'top_products_chart': {'labels': top_labels, 'data': top_data},
                'category_chart': {'labels': cat_labels, 'data': cat_data}
            }

        except Exception as e:
            print(f"\n❌ LỖI DASHBOARD: {e}\n")
            return default_data