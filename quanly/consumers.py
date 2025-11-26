# quanly/consumers.py

import json
import asyncio
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.consumer import AsyncConsumer
from asgiref.sync import sync_to_async
from django.utils import timezone
from django.db.models import Sum
from decimal import Decimal

from .tasks import auto_shutdown_prepaid_sessions
from .models import May, PhienSuDung, TinNhan # <--- Import TinNhan

class AutoShutdownConsumer(AsyncConsumer):
    # ... (Giữ nguyên class này như cũ) ...
    async def connect(self): pass 
    async def disconnect(self, close_code): pass 
    async def __aenter__(self):
        self.task = asyncio.create_task(self.run_task({}))
        return self
    async def __aexit__(self, exc_type, exc, tb):
        self.task.cancel()
    async def run_task(self, event):
        while True:
            try:
                await sync_to_async(auto_shutdown_prepaid_sessions)()
            except Exception as e:
                print(f"Lỗi Worker: {e}")
            await asyncio.sleep(30)

# Consumer cho Máy Trạm (Client)
class MachineClientConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.may_id = self.scope['url_route']['kwargs']['pk']
        self.group_name = f'machine_{self.may_id}'

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send_initial_status()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    # Nhận tin nhắn từ Client (JavaScript gửi lên)
    async def receive(self, text_data):
        data = json.loads(text_data)
        
        # Nếu là tin nhắn Chat
        if data.get('action') == 'CHAT_CLIENT_TO_SERVER':
            message = data.get('message')
            
            # 1. Lưu vào DB
            await self.save_message(self.may_id, message, is_staff=False)
            
            # 2. Gửi cho POS (Nhóm chung cho nhân viên)
            await self.channel_layer.group_send(
                "pos_group",
                {
                    "type": "pos_chat_message",
                    "may_id": self.may_id,
                    "message": message,
                    "is_staff": False
                }
            )
            # 3. Phản hồi lại chính máy này (để hiện lên khung chat là đã gửi)
            await self.send(text_data=json.dumps({
                "action": "NEW_CHAT_MESSAGE",
                "message": message,
                "is_staff": False
            }))

    async def machine_signal(self, event):
        await self.send(text_data=json.dumps(event['data']))

    # Hàm này nhận tin nhắn chat từ POS gửi tới máy này
    async def chat_signal(self, event):
        await self.send(text_data=json.dumps({
            "action": "NEW_CHAT_MESSAGE",
            "message": event['message'],
            "is_staff": True
        }))

    @sync_to_async
    def save_message(self, may_id, text, is_staff):
        may = May.objects.get(pk=may_id)
        TinNhan.objects.create(may=may, noi_dung=text, is_tu_nhan_vien=is_staff)

    # ... (Giữ nguyên các hàm send_initial_status và calculate_current_status cũ) ...
    async def send_initial_status(self):
        try:
            data = await sync_to_async(self.calculate_current_status)(self.may_id)
            if data:
                await self.send(text_data=json.dumps({
                    "action": "UPDATE_STATUS",
                    "balance": data['balance'],
                    "remaining_seconds": data['remaining_seconds'],
                    "total_spent": data['total_spent']
                }))
        except Exception: pass

    def calculate_current_status(self, may_id):
        # ... (Giữ nguyên logic cũ) ...
        try:
            may = May.objects.get(pk=may_id)
            phien = PhienSuDung.objects.filter(may=may, trang_thai='DANG_DIEN_RA').select_related('khach_hang', 'may__loai_may').first()
            if not phien: return None
            current_time = timezone.now()
            duration_seconds = (current_time - phien.thoi_gian_bat_dau).total_seconds()
            duration_hours = Decimal(duration_seconds) / Decimal(3600)
            tien_gio = duration_hours * may.loai_may.don_gia_gio
            don_hang_chua_tt = phien.cac_don_hang.filter(da_thanh_toan=False)
            tien_dich_vu = (don_hang_chua_tt.aggregate(total=Sum("tong_tien"))["total"] or Decimal("0.00"))
            tong_chi_phi = tien_gio + tien_dich_vu
            if phien.hinh_thuc == 'TRA_TRUOC' and phien.khach_hang:
                so_du_con_lai = phien.khach_hang.so_du - tong_chi_phi
                seconds_left = float((so_du_con_lai / may.loai_may.don_gia_gio) * 3600) if may.loai_may.don_gia_gio > 0 else 999999
                return {"balance": float(so_du_con_lai), "remaining_seconds": seconds_left, "total_spent": float(tong_chi_phi)}
            else:
                return {"balance": "N/A", "remaining_seconds": -1, "total_spent": float(tong_chi_phi)}
        except Exception: return None


# Consumer MỚI cho POS (Nhân viên)
class PosConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.group_name = "pos_group"
        # Kiểm tra quyền staff (nếu cần)
        if self.scope["user"].is_staff:
            await self.channel_layer.group_add(self.group_name, self.channel_name)
            await self.accept()
        else:
            await self.close()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    # Nhận tin nhắn từ POS gửi lên (Nhân viên trả lời)
    async def receive(self, text_data):
        data = json.loads(text_data)
        
        if data.get('action') == 'CHAT_SERVER_TO_CLIENT':
            may_id = data.get('may_id')
            message = data.get('message')
            
            # 1. Lưu DB
            await self.save_message(may_id, message, is_staff=True)
            
            # 2. Gửi xuống máy trạm cụ thể
            await self.channel_layer.group_send(
                f"machine_{may_id}",
                {
                    "type": "chat_signal", # Gọi hàm chat_signal ở MachineClientConsumer
                    "message": message
                }
            )
            
            # 3. Gửi lại POS (để hiện tin nhắn mình vừa gửi vào khung chat)
            await self.send(text_data=json.dumps({
                "action": "NEW_CHAT_MESSAGE",
                "may_id": may_id,
                "message": message,
                "is_staff": True
            }))

    # Nhận tin nhắn từ máy trạm chuyển tới group POS
    async def pos_chat_message(self, event):
        await self.send(text_data=json.dumps({
            "action": "NEW_CHAT_MESSAGE",
            "may_id": event['may_id'],
            "message": event['message'],
            "is_staff": event['is_staff']
        }))

    @sync_to_async
    def save_message(self, may_id, text, is_staff):
        may = May.objects.get(pk=may_id)
        TinNhan.objects.create(may=may, noi_dung=text, is_tu_nhan_vien=is_staff)