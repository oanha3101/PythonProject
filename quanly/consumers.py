# quanly/consumers.py

import asyncio
from channels.consumer import AsyncConsumer
from asgiref.sync import sync_to_async
from django.utils import timezone
from .tasks import auto_shutdown_prepaid_sessions 

class AutoShutdownConsumer(AsyncConsumer):
    
    async def connect(self):
        pass 
        
    async def disconnect(self, close_code):
        pass 
        
    async def __aenter__(self):
        # Kích hoạt task khi consumer khởi động
        self.task = asyncio.create_task(self.run_task({}))
        return self

    async def __aexit__(self, exc_type, exc, tb):
        # Hủy task khi consumer dừng
        self.task.cancel()
        
    async def run_task(self, event):
        while True:
            try:
                # Chạy logic kiểm tra tắt máy
                shutdown_count = await sync_to_async(auto_shutdown_prepaid_sessions)()
                if shutdown_count > 0:
                    print(f"[{timezone.now().strftime('%H:%M:%S')}] Auto-Shutdown: Đã ngắt {shutdown_count} phiên trả trước.")
            except Exception as e:
                print(f"Lỗi trong worker loop: {e}")
            
            # Chờ 30 giây trước khi chạy lại
            await asyncio.sleep(30)