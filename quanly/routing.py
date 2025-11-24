# quanly/routing.py
from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    # Đường dẫn cho Máy Trạm kết nối
    re_path(r'ws/client/(?P<pk>\d+)/$', consumers.MachineClientConsumer.as_asgi()),
]

worker_urlpatterns = [
    re_path(r'^worker/auto_shutdown/$', consumers.AutoShutdownConsumer.as_asgi()),
]