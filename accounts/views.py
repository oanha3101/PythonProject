# accounts/views.py

from django.shortcuts import render, redirect
from django.urls import reverse_lazy
from django.contrib.auth.views import LoginView
from django.contrib.auth import logout
from django.conf import settings

class CustomLoginView(LoginView):
    # 👇 SỬA DÒNG NÀY ĐỂ KHỚP VỚI THƯ MỤC CỦA BẠN
    template_name = 'accounts/login.html' 

    def get_success_url(self):
        user = self.request.user
        
        if user.is_authenticated:
            # 1. Nếu user là Admin Cấp cao
            if user.loai_tai_khoan == 'ADMIN':
                return reverse_lazy('dashboard_home') 
                
            # 2. Nếu user là Staff/Nhân viên
            elif user.is_staff and user.loai_tai_khoan == 'NHANVIEN':
                return reverse_lazy('pos-view') 
            
            # Nếu là Khách hàng
            elif user.loai_tai_khoan == 'KHACHHANG':
                 return reverse_lazy('home') 
            
        return super().get_success_url()

def custom_logout_view(request):
    logout(request)
    return redirect(getattr(settings, 'LOGOUT_REDIRECT_URL', 'login'))