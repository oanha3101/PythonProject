# quanlynet/settings.py

from pathlib import Path
import os

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# ==============================================================================
# 1. CẤU HÌNH CƠ BẢN & BẢO MẬT
# ==============================================================================

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = 'django-insecure-r-#%nx%en@rh7yyln*rvf&s2rq5@0bac8^+@_x)p9k^g-3n=)^'

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = True

ALLOWED_HOSTS = ['*'] # Cho phép mọi host để dễ test mạng LAN

# ==============================================================================
# 2. ỨNG DỤNG (INSTALLED APPS)
# ==============================================================================

INSTALLED_APPS = [
    # --- 1. Admin Interface & ASGI (Bắt buộc ở trên cùng) ---
    'jazzmin',          # Giao diện Admin đẹp
    'daphne',           # ASGI Server cho WebSocket (Phải đứng trước staticfiles)

    # --- 2. Django Apps Mặc Định ---
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize', # Hỗ trợ format số tiền trong template

    # --- 3. Thư viện bên thứ 3 ---
    'rest_framework',       # Tạo API
    'channels',             # WebSocket
    'django_apscheduler',   # Chạy tác vụ ngầm (Tắt máy tự động)

    # --- 4. Ứng dụng của Dự án (My Apps) ---
    'accounts.apps.AccountsConfig', # Quản lý tài khoản
    'dashboard.apps.DashboardConfig', # Trang quản trị thống kê
    'quanly.apps.QuanLyConfig',       # Logic POS bán hàng
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'quanlynet.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, "templates")], # Thư mục templates gốc
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
CELERY_BEAT_SCHEDULE = {
    'auto-shutdown-sessions-every-30-seconds': {
        'task': 'quanly.tasks.auto_shutdown_task',
        'schedule': 30.0,  # chạy mỗi 30 giây
    },
}
USE_L10N = True
USE_THOUSAND_SEPARATOR = True

THOUSAND_SEPARATOR = '.'
DECIMAL_SEPARATOR = ','

STATICFILES_DIRS = [
    BASE_DIR / "static",
    BASE_DIR / "quanly" / "static",
]


# ==============================================================================
# 3. CẤU HÌNH SERVER (WSGI & ASGI)
# ==============================================================================

WSGI_APPLICATION = 'quanlynet.wsgi.application'
ASGI_APPLICATION = 'quanlynet.asgi.application'

# ==============================================================================
# 4. CƠ SỞ DỮ LIỆU (DATABASE)
# ==============================================================================

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': 'quanlynet_db',  
        'USER': 'root',           
        'PASSWORD': '',           
        'HOST': 'localhost',
        'PORT': '3306',
    }
}

# ==============================================================================
# 5. CHANNEL LAYERS (REDIS CHO WEBSOCKET)
# ==============================================================================

# quanlynet/settings.py

CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            "hosts": [('127.0.0.1', 6379)], # Đảm bảo là 6379
        },
    },
}

# ==============================================================================
# 6. XÁC THỰC (AUTH)
# ==============================================================================

AUTH_USER_MODEL = 'accounts.TaiKhoan' # Model User tùy chỉnh

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LOGIN_URL = 'login' 
LOGIN_REDIRECT_URL = '/dashboard/' 
LOGOUT_REDIRECT_URL = '/accounts/login/' 

# ==============================================================================
# 7. QUỐC TẾ HÓA (I18N) & TĨNH (STATIC)
# ==============================================================================

LANGUAGE_CODE = 'vi'
TIME_ZONE = 'Asia/Ho_Chi_Minh'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'


DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ==============================================================================
# 8. CẤU HÌNH GIAO DIỆN ADMIN (JAZZMIN)
# ==============================================================================

JAZZMIN_SETTINGS = {
    "site_title": "Quản Lý Quán Net",
    "site_header": "Quản Net Pro",
    "site_brand": "Quản Net Pro",
    "site_logo": None,
    "welcome_sign": "Chào mừng đến với trang quản trị Quản Net Pro",
    "copyright": "Quản Net Pro Ltd",
    "show_ui_builder": False,
}


MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')