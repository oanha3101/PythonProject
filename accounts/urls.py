# accounts/urls.py

from django.urls import path
from django.contrib.auth import views as auth_views
from .views import CustomLoginView, custom_logout_view
from django.conf import settings # <<< CẦN THÊM DÒNG NÀY

urlpatterns = [
    # Login tùy chỉnh
    path('login/', CustomLoginView.as_view(), name='login'),
    
    # Logout (next_page sẽ lấy từ LOGOUT_REDIRECT_URL trong settings)
    path('logout/', custom_logout_view, name='logout'),
    
    # ... (Các URL khác)
]