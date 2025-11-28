# quanlynet/urls.py

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
# 👇 Thêm dòng này để dùng tính năng chuyển hướng
from django.views.generic import RedirectView 

urlpatterns = [
    path('admin/', admin.site.urls),

    # 👇 SỬA DÒNG NÀY: Thêm 'accounts/' vào đằng trước
    path('accounts/', include('accounts.urls')), 
    
    # 👇 THÊM DÒNG NÀY: Để khi vào trang chủ (http://127.0.0.1:9000/) 
    # nó tự nhảy sang /accounts/login/ thay vì báo lỗi 404
    path('', RedirectView.as_view(url='/accounts/login/', permanent=False)),

    path('dashboard/', include('dashboard.urls')),
    path('api/dashboard/', include('dashboard.api_urls')),
    path('pos/', include('quanly.urls')), 
    path('api/', include('quanly.api_urls')), 
]

# 👇👇👇 BẮT BUỘC PHẢI CÓ ĐOẠN NÀY ĐỂ HIỆN ẢNH 👇👇👇
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)