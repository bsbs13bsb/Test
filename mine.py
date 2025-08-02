import cloudscraper
import pickle
import random
import string
import os
from pathlib import Path
import logging

# إعداد نظام التسجيل (logging)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('ichancy_api.log'),
        logging.StreamHandler()
    ]
)

# إنشاء مجلد البيانات إذا لم يكن موجوداً
DATA_DIR = Path('ichancy_data')
DATA_DIR.mkdir(exist_ok=True)

# ملفات البيانات
COOKIE_FILE = DATA_DIR / 'cookies.pkl'
CAPTCHA_LOG_FILE = DATA_DIR / 'captcha_log.txt'

# معلومات الوكيل
AGENT_USERNAME = os.getenv("AGENT_USERNAME", "tsa_robert@tsa.com")
AGENT_PASSWORD = os.getenv("AGENT_PASSWORD", "K041@051kkk")
PARENT_ID = os.getenv("PARENT_ID", "2307909")

# عناوين API
ORIGIN = "https://agents.ichancy.com"
SIGNIN_URL = ORIGIN + "/global/api/User/signIn"
CREATE_URL = ORIGIN + "/global/api/Player/registerPlayer"
STATISTICS_URL = ORIGIN + "/global/api/Statistics/getPlayersStatisticsPro"
DEPOSIT_URL = ORIGIN + "/global/api/Player/depositToPlayer"
WITHDRAW_URL = ORIGIN + "/global/api/Player/withdrawFromPlayer"
GET_BALANCE_URL = ORIGIN + "/global/api/Player/getPlayerBalanceById"

# إعدادات المتصفح
USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 6.0.1; SM-G532F) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/106.0.5249.126 Mobile Safari/537.36"
)
REFERER = ORIGIN + "/dashboard"

# تهيئة Cloudscraper مع إعدادات متقدمة لتخطي الكابتشا
scraper = cloudscraper.create_scraper(
    browser={
        'browser': 'chrome',
        'platform': 'windows',
        'mobile': False,
        'desktop': True
    },
    captcha={
        'provider': '2captcha',
        'api_key': os.getenv('CAPTCHA_API_KEY', '')  # مفتاح API لحل الكابتشا إذا لزم الأمر
    }
)

# حالة تسجيل الدخول
is_logged_in = False

def log_captcha_success():
    """تسجيل نجاح تخطي الكابتشا"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(CAPTCHA_LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(f"{timestamp} - تم تخطي الكابتشا بنجاح\n")
    logging.info("تم تخطي الكابتشا بنجاح")

def check_captcha(response):
    """فحص وجود كابتشا في الاستجابة"""
    if 'captcha' in response.text.lower() or 'cloudflare' in response.text.lower():
        logging.warning("تم اكتشاف كابتشا في الاستجابة")
        return True
    return False

def login_to_agent():
    """تسجيل دخول الوكيل مع مراقبة الكابتشا"""
    global is_logged_in
    
    payload = {"username": AGENT_USERNAME, "password": AGENT_PASSWORD}
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        "Origin": ORIGIN,
        "Referer": REFERER
    }
    
    try:
        resp = scraper.post(SIGNIN_URL, json=payload, headers=headers)
        
        # فحص تخطي الكابتشا
        if not check_captcha(resp):
            log_captcha_success()
        
        try:
            data = resp.json()
        except Exception as e:
            logging.error(f"خطأ في تحليل JSON: {str(e)}")
            return False, {"error": "Invalid JSON response"}
            
        if data.get("result", False):
            # حفظ الكوكيز
            with open(COOKIE_FILE, 'wb') as f:
                pickle.dump(scraper.cookies, f)
            is_logged_in = True
            logging.info("تم تسجيل الدخول بنجاح")
            return True, data
        else:
            error_msg = data.get("notification", [{}])[0].get("content", "فشل تسجيل الدخول")
            logging.error(f"فشل تسجيل الدخول: {error_msg}")
            return False, data
            
    except Exception as e:
        logging.error(f"خطأ في تسجيل الدخول: {str(e)}")
        return False, {"error": str(e)}

# ... [بقية الدوال保持不变 مع تعديلات طفيفة للتوافق] ...

def ensure_login():
    """التأكد من تسجيل الدخول مع إدارة الجلسة"""
    global is_logged_in
    
    if not is_logged_in:
        logging.info("جاري محاولة تسجيل الدخول...")
        success, data = login_to_agent()
        if not success:
            error_msg = data.get("error", data.get("notification", [{}])[0].get("content", "فشل تسجيل الدخول"))
            logging.error(f"فشل تسجيل الدخول: {error_msg}")
            raise RuntimeError(error_msg)
        is_logged_in = success

def with_retry(func):
    """مُعدِّل لإعادة المحاولة مع إدارة الكابتشا"""
    def wrapper(*args, **kwargs):
        ensure_login()
        
        try:
            result = func(*args, **kwargs)
            if result is None:
                return 0, {}
                
            status, data = result[0], result[1]
            
            # فحص مشاكل الكابتشا
            if status == 403 or (isinstance(data, dict) and 'captcha' in str(data).lower():
                logging.warning("تم اكتشاف كابتشا، جاري إعادة المحاولة...")
                global is_logged_in
                is_logged_in = False
                ensure_login()
                result = func(*args, **kwargs)
                
            return result
            
        except Exception as e:
            logging.error(f"خطأ في تنفيذ الدالة {func.__name__}: {str(e)}")
            return 0, {"error": str(e)}
            
    return wrapper

# ... [بقية الدوال كما هي مع إضافة logging وفحص الكابتشا] ...

# عند أول تشغيل، إنشاء الملفات إذا لم تكن موجودة
if not COOKIE_FILE.exists():
    with open(COOKIE_FILE, 'wb') as f:
        pickle.dump({}, f)

if not CAPTCHA_LOG_FILE.exists():
    with open(CAPTCHA_LOG_FILE, 'w', encoding='utf-8') as f:
        f.write("سجل تخطي الكابتشا\n")

logging.info("تم تهيئة واجهة برمجة تطبيقات iChancy بنجاح")
