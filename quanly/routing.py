# quanly/routing.py
from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    # Máy trạm kết nối
    re_path(r'ws/client/(?P<pk>\d+)/$', consumers.MachineClientConsumer.as_asgi()),
    # POS kết nối (MỚI)
    re_path(r'ws/pos/chat/$', consumers.PosConsumer.as_asgi()),
]

worker_urlpatterns = [
    re_path(r'^worker/auto_shutdown/$', consumers.AutoShutdownConsumer.as_asgi()),
]