"""متجر إلكتروني عربي بسيط: FastAPI + SQLite. جاهز للنشر لاحقًا على VPS."""
import csv, hashlib, hmac, html, io, json, math, os, re, secrets, smtplib, sqlite3, threading, time, urllib.request
from email.message import EmailMessage
from contextlib import closing
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.middleware.gzip import GZipMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DB_PATH", BASE / "store.db"))
UPLOAD_DIR = BASE / "static" / "uploads"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    SECRET_KEY = secrets.token_hex(32)  # تطوير فقط؛ في الإنتاج عيّن SECRET_KEY ثابتًا
MAX_IMAGE = 5 * 1024 * 1024
GOVERNORATES = ["القاهرة","الجيزة","الإسكندرية","القليوبية","الدقهلية","الشرقية","الغربية","المنوفية","البحيرة","كفر الشيخ","دمياط","بورسعيد","الإسماعيلية","السويس","الفيوم","بني سويف","المنيا","أسيوط","سوهاج","قنا","الأقصر","أسوان","البحر الأحمر","الوادي الجديد","مطروح","شمال سيناء","جنوب سيناء"]
PAYMENTS = {"cod": "الدفع عند الاستلام", "vodafone": "فودافون كاش", "instapay": "إنستا باي"}
STATUSES = {"new": "جديد", "confirmed": "تم التأكيد", "shipped": "تم الشحن", "delivered": "تم التسليم", "cancelled": "ملغي"}

# ---------- اللغة (عربي / English) ----------
GOVERNORATES_EN = {"القاهرة":"Cairo","الجيزة":"Giza","الإسكندرية":"Alexandria","القليوبية":"Qalyubia",
"الدقهلية":"Dakahlia","الشرقية":"Sharqia","الغربية":"Gharbia","المنوفية":"Monufia","البحيرة":"Beheira",
"كفر الشيخ":"Kafr El Sheikh","دمياط":"Damietta","بورسعيد":"Port Said","الإسماعيلية":"Ismailia",
"السويس":"Suez","الفيوم":"Faiyum","بني سويف":"Beni Suef","المنيا":"Minya","أسيوط":"Asyut",
"سوهاج":"Sohag","قنا":"Qena","الأقصر":"Luxor","أسوان":"Aswan","البحر الأحمر":"Red Sea",
"الوادي الجديد":"New Valley","مطروح":"Matrouh","شمال سيناء":"North Sinai","جنوب سيناء":"South Sinai"}
PAYMENTS_I18N = {"ar": PAYMENTS, "en": {"cod":"Cash on delivery","vodafone":"Vodafone Cash","instapay":"InstaPay"}}
STATUSES_I18N = {"ar": STATUSES, "en": {"new":"New","confirmed":"Confirmed","shipped":"Shipped","delivered":"Delivered","cancelled":"Cancelled"}}

T = {
"ar": {
 "home":"الرئيسية","wishlist":"المفضلة","track":"تتبع طلبك","cart":"السلة","login":"تسجيل الدخول",
 "register":"حساب جديد","account":"حسابي","products":"المنتجات","search_ph":"ابحث عن منتج...","search":"بحث",
 "all":"الكل","sort":"الفرز","sort_new":"الأحدث","sort_price_asc":"السعر: من الأقل","sort_price_desc":"السعر: من الأعلى",
 "sort_available":"المتاح أولًا","available_only":"المتاح فقط","no_products":"لا توجد منتجات مطابقة حاليًا. جرّب بحثًا تاني أو شيل الفلاتر.",
 "hero_title":"أهلًا بيك في","hero_text":"منتجات مختارة بعناية، توصيل لكل محافظات مصر، والدفع عند الاستلام. اعمل حسابك واطلب في دقايق وتابع طلبك خطوة بخطوة.",
 "shop_now":"اتسوق دلوقتي","perk_cod":"💵 دفع عند الاستلام","perk_delivery":"🚚 توصيل للمحافظات","perk_track":"📦 تتبع الطلب",
 "add_cart":"أضف للسلة","out_stock":"نفدت الكمية","low_stock":"باقي كمية قليلة","in_stock":"متاح","available_n":"متاح",
 "not_found":"غير موجود","page_not_found":"الصفحة مش موجودة","page_not_found_text":"الرابط ده مش موجود أو اتنقل. ارجع للرئيسية وكمّل تسوق.","skip_to_content":"تخطي للمحتوى","product_gone":"المنتج غير موجود أو غير منشور.","related":"منتجات ذات صلة","qty":"الكمية",
 "go_cart":"روح للسلة","cod_delivery_note":"💵 الدفع عند الاستلام متاح &nbsp;•&nbsp; 🚚 توصيل لكل المحافظات",
 "loading":"جاري التحميل...","wish_empty":"المفضلة فاضية. دوس على القلب ♡ في أي منتج عشان تحفظه هنا.",
 "product":"المنتج","price":"السعر","status":"الحالة","move_cart":"انقل للسلة","delete":"حذف",
 "cart_title":"سلة الشراء","loading_cart":"جاري تحميل السلة...","checkout":"إتمام الطلب","continue":"كمّل تسوق",
 "cart_empty":"السلة فاضية.","see_products":"شوف المنتجات","total_before_shipping":"الإجمالي قبل الشحن",
 "full_name":"الاسم بالكامل","mobile":"رقم الموبايل (مصري)","governorate":"المحافظة","choose_gov":"اختر المحافظة",
 "shipping":"الشحن","city":"المدينة / المركز","address":"العنوان بالتفصيل","coupon_opt":"كود الخصم (اختياري)",
 "coupon_ph":"مثال: SAKR10","apply":"تطبيق","notes_opt":"ملاحظات (اختياري)","pay_method":"طريقة الدفع",
 "unavailable_now":"غير متاح حاليًا","confirm_order":"تأكيد الطلب","subtotal":"المجموع","coupon_discount":"خصم الكوبون",
 "total":"الإجمالي","back_store":"ارجع للمتجر","coupon_applied":"اتطبق الكوبون ✓ خصم","coupon_bad":"الكوبون غير صحيح",
 "problem":"حصلت مشكلة، راجع البيانات","order_done":"تم استلام طلبك ✅","order_code":"كود الطلب",
 "keep_code":"احتفظ بالكود لتتبع الطلب مع رقم موبايلك.","track_title":"تتبع طلبك","mobile_plain":"رقم الموبايل",
 "track_btn":"تتبع","order_not_found":"لم يتم العثور على طلب بهذا الكود ورقم الموبايل",
 "create_account":"اعمل حساب جديد","email":"البريد الإلكتروني","password":"كلمة السر","password_min":"كلمة السر (8 حروف على الأقل)",
 "password_confirm":"تأكيد كلمة السر","have_account":"عندك حساب؟","no_account":"لسه معندكش حساب؟",
 "login_id":"الإيميل أو رقم الموبايل","forgot":"نسيت كلمة السر؟","enter":"دخول",
 "verify_title":"تأكيد الإيميل","verify_text":"بعتنا كود تأكيد من 6 أرقام إلى إيميلك. اكتبه هنا عشان تفعّل حسابك.",
 "code":"كود التأكيد","verify_btn":"تأكيد","resend":"إعادة إرسال الكود","resend_sent":"لو الإيميل مسجل ولسه ما اتأكدش، هيوصلك كود جديد خلال دقائق.",
 "forgot_title":"نسيت كلمة السر","forgot_text":"اكتب إيميل حسابك وهنبعتلك كود من 6 أرقام تعيّن بيه كلمة سر جديدة.",
 "send_code":"ابعت الكود","forgot_sent":"لو الإيميل ده مسجل عندنا، هيوصلك كود خلال دقائق. شيّك على البريد الوارد والسبام.",
 "reset_title":"كلمة سر جديدة","new_password":"كلمة السر الجديدة (8 حروف على الأقل)","save_password":"حفظ كلمة السر",
 "email_not_active":"خدمة الإيميل مش مفعّلة حاليًا، فمش هنقدر نبعت كود. جرّب تاني بعدين أو تواصل مع المتجر.",
 "email_send_failed":"ما قدرناش نبعت الإيميل دلوقتي. جرّب إعادة الإرسال بعد شوية.",
 "my_orders":"طلباتي","order_date":"التاريخ","reorder":"اطلب تاني","no_orders":"لسه ما عملتش أي طلب.",
 "saved_address":"عنوان التوصيل المحفوظ","save_address":"حفظ العنوان","change_password":"تغيير كلمة السر",
 "current_password":"كلمة السر الحالية","logout":"تسجيل الخروج","show_password":"إظهار كلمة السر","hide_password":"إخفاء كلمة السر","back_account":"رجوع لحسابي","order":"طلب",
 "address_label":"العنوان","payment_label":"الدفع","name_label":"الاسم",
 "email_section":"البريد الإلكتروني","email_verified":"الإيميل مؤكد ✓","email_unverified":"الإيميل لسه ما اتأكدش",
 "add_email":"ضيف إيميلك عشان توصلك تأكيدات الطلبات وتقدر تسترجع كلمة السر",
 "save_email":"حفظ وإرسال كود التأكيد","change_email":"تغيير الإيميل",
 "footer_about":"منتجات حقيقية بتوصيل لكل محافظات مصر، وطلبك بيوصلك لحد باب البيت.",
 "quick_links":"روابط سريعة","pay_delivery":"الدفع والتوصيل",
 "footer_perks":"💵 الدفع عند الاستلام متاح<br>🚚 توصيل لكل المحافظات<br>📦 كل عميل بحسابه وطلباته محفوظة",
 "contact":"تواصل معانا","whatsapp":"واتساب","contact_fallback":"من خلال حسابك ومتابعة طلبك في الموقع.",
 "rights":"كل الحقوق محفوظة","see_cart_order":"شوف السلة واطلب","cart_items":"منتج",
 "toast_added":"اتضاف للسلة ✓","toast_max_qty":"دي كل الكمية المتاحة من المنتج ده",
 "toast_wish_add":"اتضاف للمفضلة ♥","toast_wish_remove":"اتشال من المفضلة","toast_coupon":"اتطبق كود الخصم ✓",
 "toast_reorder":"رجعنا منتجات طلبك للسلة ✓","reorder_unavailable":"منتجات الطلب ده مش متاحة حاليًا",
 "tl_new":"تم استلام الطلب","tl_confirmed":"تم التأكيد","tl_shipped":"تم الشحن","tl_delivered":"تم التسليم","tl_cancelled":"تم إلغاء الطلب",
 "desc_default":"منتجات حقيقية مع توصيل لكل محافظات مصر، والدفع عند الاستلام متاح.",
 # أخطاء
 "err_name":"اكتب الاسم بالكامل","err_phone":"رقم الموبايل المصري غير صحيح","err_email":"اكتب إيميل صحيح",
 "err_password_len":"كلمة السر لازم تكون 8 حروف على الأقل","err_password_match":"كلمتا السر مش زي بعض",
 "err_phone_taken":"الرقم ده مسجل قبل كده، سجّل دخولك","err_email_taken":"الإيميل ده مسجل قبل كده، سجّل دخولك",
 "err_login":"الإيميل/الموبايل أو كلمة السر غلط","err_attempts":"محاولات كتيرة، حاول بعد 10 دقائق",
 "err_code":"الكود غلط أو انتهت صلاحيته، اطلب كود جديد","err_code_attempts":"محاولات كتيرة على الكود ده، اطلب كود جديد",
 "err_resend_wait":"استنى دقيقة قبل ما تطلب كود جديد","err_code_limit":"طلبت أكواد كتير، حاول بعد ساعة",
 "err_current_password":"كلمة السر الحالية غلط","msg_password_changed":"اتغيرت كلمة السر بنجاح",
 "msg_address_saved":"اتحفظ العنوان بنجاح","msg_email_verified":"اتأكد إيميلك بنجاح ✓",
 "err_login_first":"سجّل دخولك أو اعمل حساب الأول عشان تطلب","err_login_first_short":"سجّل دخولك الأول",
 "err_bad_data":"بيانات غير صالحة","err_address":"اكتب المحافظة والمدينة والعنوان بالتفصيل",
 "err_payment":"طريقة دفع غير صالحة","err_vodafone_off":"فودافون كاش غير متاح حاليًا، اختر الدفع عند الاستلام",
 "err_instapay_off":"إنستا باي غير متاح حاليًا، اختر الدفع عند الاستلام","err_cart_empty":"السلة فاضية",
 "err_cart_bad":"بيانات سلة غير صالحة","err_qty":"كمية غير صالحة","err_gov":"المحافظة غير متاحة للتوصيل حاليًا",
 "err_product_unavailable":"منتج غير متاح في السلة","err_stock":"الكمية المتاحة من «{name}» لا تكفي",
 "err_coupon_used":"كود الخصم وصل لحد الاستخدام","err_order_code":"تعذر إنشاء كود طلب، حاول مرة أخرى",
 "err_track_data":"اكتب كود الطلب ورقم موبايل صحيح","err_coupon_write":"اكتب كود الخصم",
 "err_coupon_bad":"كود الخصم غير صحيح أو موقوف","err_coupon_expired":"كود الخصم انتهت صلاحيته",
 "err_coupon_min":"الكوبون يشتغل على طلبات من {amount} فأكثر",
 "transfer_vodafone":"حوّل على فودافون كاش:","transfer_instapay":"حوّل على إنستا باي:","then_confirm":"ثم أكّد الطلب.",
 "verify_first":"أكّد إيميلك الأول عشان تقدر تدخل وتطلب",
},
"en": {
 "home":"Home","wishlist":"Wishlist","track":"Track order","cart":"Cart","login":"Sign in",
 "register":"Create account","account":"My account","products":"Products","search_ph":"Search products...","search":"Search",
 "all":"All","sort":"Sort","sort_new":"Newest","sort_price_asc":"Price: low to high","sort_price_desc":"Price: high to low",
 "sort_available":"Available first","available_only":"Available only","no_products":"No matching products right now. Try another search or clear the filters.",
 "hero_title":"Welcome to","hero_text":"Carefully picked products, delivery to every governorate in Egypt, and cash on delivery. Create your account, order in minutes, and track your order step by step.",
 "shop_now":"Shop now","perk_cod":"💵 Cash on delivery","perk_delivery":"🚚 Delivery across Egypt","perk_track":"📦 Order tracking",
 "add_cart":"Add to cart","out_stock":"Out of stock","low_stock":"Only a few left","in_stock":"In stock","available_n":"Available",
 "not_found":"Not found","page_not_found":"Page not found","page_not_found_text":"This link does not exist or has moved. Head back home and keep shopping.","skip_to_content":"Skip to content","product_gone":"This product does not exist or is not published.","related":"Related products","qty":"Quantity",
 "go_cart":"Go to cart","cod_delivery_note":"💵 Cash on delivery available &nbsp;•&nbsp; 🚚 Delivery to all governorates",
 "loading":"Loading...","wish_empty":"Your wishlist is empty. Tap the heart ♡ on any product to save it here.",
 "product":"Product","price":"Price","status":"Status","move_cart":"Move to cart","delete":"Remove",
 "cart_title":"Shopping cart","loading_cart":"Loading your cart...","checkout":"Checkout","continue":"Continue shopping",
 "cart_empty":"Your cart is empty.","see_products":"Browse products","total_before_shipping":"Total before shipping",
 "full_name":"Full name","mobile":"Mobile number (Egypt)","governorate":"Governorate","choose_gov":"Choose governorate",
 "shipping":"Shipping","city":"City / district","address":"Detailed address","coupon_opt":"Discount code (optional)",
 "coupon_ph":"e.g. SAKR10","apply":"Apply","notes_opt":"Notes (optional)","pay_method":"Payment method",
 "unavailable_now":"currently unavailable","confirm_order":"Confirm order","subtotal":"Subtotal","coupon_discount":"Coupon discount",
 "total":"Total","back_store":"Back to store","coupon_applied":"Coupon applied ✓ discount","coupon_bad":"Invalid coupon",
 "problem":"Something went wrong, please check your details","order_done":"Order received ✅","order_code":"Order code",
 "keep_code":"Keep this code to track your order with your mobile number.","track_title":"Track your order","mobile_plain":"Mobile number",
 "track_btn":"Track","order_not_found":"No order found with this code and mobile number",
 "create_account":"Create a new account","email":"Email address","password":"Password","password_min":"Password (at least 8 characters)",
 "password_confirm":"Confirm password","have_account":"Already have an account?","no_account":"New here?",
 "login_id":"Email or mobile number","forgot":"Forgot your password?","enter":"Sign in",
 "verify_title":"Verify your email","verify_text":"We sent a 6-digit verification code to your email. Enter it here to activate your account.",
 "code":"Verification code","verify_btn":"Verify","resend":"Resend code","resend_sent":"If this email is registered and not yet verified, a new code will arrive within minutes.",
 "forgot_title":"Forgot password","forgot_text":"Enter your account email and we will send a 6-digit code to set a new password.",
 "send_code":"Send code","forgot_sent":"If this email is registered with us, a code will arrive within minutes. Check your inbox and spam folder.",
 "reset_title":"New password","new_password":"New password (at least 8 characters)","save_password":"Save password",
 "email_not_active":"Email sending is not activated yet, so we cannot send a code. Please try again later or contact the store.",
 "email_send_failed":"We could not send the email right now. Please try resending in a little while.",
 "my_orders":"My orders","order_date":"Date","reorder":"Order again","no_orders":"You have not placed any orders yet.",
 "saved_address":"Saved delivery address","save_address":"Save address","change_password":"Change password",
 "current_password":"Current password","logout":"Sign out","show_password":"Show password","hide_password":"Hide password","back_account":"Back to my account","order":"Order",
 "address_label":"Address","payment_label":"Payment","name_label":"Name",
 "email_section":"Email address","email_verified":"Email verified ✓","email_unverified":"Email not verified yet",
 "add_email":"Add your email to receive order confirmations and recover your password",
 "save_email":"Save and send verification code","change_email":"Change email",
 "footer_about":"Real products delivered to every governorate in Egypt, right to your door.",
 "quick_links":"Quick links","pay_delivery":"Payment & delivery",
 "footer_perks":"💵 Cash on delivery available<br>🚚 Delivery to all governorates<br>📦 Every customer has an account with saved orders",
 "contact":"Contact us","whatsapp":"WhatsApp","contact_fallback":"Through your account and order tracking on this site.",
 "rights":"All rights reserved","see_cart_order":"View cart & order","cart_items":"items",
 "toast_added":"Added to cart ✓","toast_max_qty":"That is all the available stock of this product",
 "toast_wish_add":"Added to wishlist ♥","toast_wish_remove":"Removed from wishlist","toast_coupon":"Discount code applied ✓",
 "toast_reorder":"Your previous order is back in the cart ✓","reorder_unavailable":"Those products are not available right now",
 "tl_new":"Order received","tl_confirmed":"Confirmed","tl_shipped":"Shipped","tl_delivered":"Delivered","tl_cancelled":"Order cancelled",
 "desc_default":"Real products with delivery to all governorates in Egypt, cash on delivery available.",
 "err_name":"Please enter your full name","err_phone":"Invalid Egyptian mobile number","err_email":"Please enter a valid email",
 "err_password_len":"Password must be at least 8 characters","err_password_match":"Passwords do not match",
 "err_phone_taken":"This mobile is already registered, please sign in","err_email_taken":"This email is already registered, please sign in",
 "err_login":"Wrong email/mobile or password","err_attempts":"Too many attempts, try again in 10 minutes",
 "err_code":"Wrong or expired code, please request a new one","err_code_attempts":"Too many attempts on this code, please request a new one",
 "err_resend_wait":"Please wait a minute before requesting a new code","err_code_limit":"Too many codes requested, try again in an hour",
 "err_current_password":"Current password is wrong","msg_password_changed":"Password changed successfully",
 "msg_address_saved":"Address saved successfully","msg_email_verified":"Your email is verified ✓",
 "err_login_first":"Sign in or create an account first to place an order","err_login_first_short":"Sign in first",
 "err_bad_data":"Invalid data","err_address":"Please enter governorate, city and detailed address",
 "err_payment":"Invalid payment method","err_vodafone_off":"Vodafone Cash is currently unavailable, choose cash on delivery",
 "err_instapay_off":"InstaPay is currently unavailable, choose cash on delivery","err_cart_empty":"Your cart is empty",
 "err_cart_bad":"Invalid cart data","err_qty":"Invalid quantity","err_gov":"Delivery to this governorate is currently unavailable",
 "err_product_unavailable":"A product in your cart is unavailable","err_stock":"Not enough stock of “{name}”",
 "err_coupon_used":"This discount code has reached its usage limit","err_order_code":"Could not create an order code, please try again",
 "err_track_data":"Enter the order code and a valid mobile number","err_coupon_write":"Enter the discount code",
 "err_coupon_bad":"Invalid or disabled discount code","err_coupon_expired":"This discount code has expired",
 "err_coupon_min":"This coupon works on orders of {amount} or more",
 "transfer_vodafone":"Transfer via Vodafone Cash:","transfer_instapay":"Transfer via InstaPay:","then_confirm":"then confirm your order.",
 "verify_first":"Verify your email first so you can sign in and order",
}}

def lang_of(request):
    try:
        q = request.query_params.get("lang", "")
        if q in ("ar", "en"):
            return q
        v = request.cookies.get("lang", "ar")
    except Exception:
        v = "ar"
    return v if v in ("ar", "en") else "ar"

def t(lang, key, **kw):
    s = T.get(lang, T["ar"]).get(key) or T["ar"].get(key, key)
    return s.format(**kw) if kw else s

def gov_label(name, lang):
    return GOVERNORATES_EN.get(name, name) if lang == "en" else name

def pay_label(method, lang):
    return PAYMENTS_I18N.get(lang, PAYMENTS).get(method, method)

def status_label(status, lang):
    return STATUSES_I18N.get(lang, STATUSES).get(status, status)

SITE_URL = os.environ.get("SITE_URL", "https://store.drivetutorial.com").rstrip("/")

# ---------- الإيميل (SMTP من متغيرات البيئة) ----------
def smtp_configured():
    return bool(os.environ.get("SMTP_HOST") and os.environ.get("SMTP_FROM"))

def send_email(to, subject, text, html_body=""):
    """يرسل إيميلًا عبر SMTP المضبوط في البيئة. يرجع True/False دون كشف أسرار."""
    if not smtp_configured() or not to:
        print("email not sent: SMTP not configured", flush=True)
        return False
    host = os.environ["SMTP_HOST"]; port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER", ""); password = os.environ.get("SMTP_PASSWORD", "")
    sender = os.environ["SMTP_FROM"]; mode = os.environ.get("SMTP_TLS", "starttls").lower()
    msg = EmailMessage()
    msg["From"] = sender; msg["To"] = to; msg["Subject"] = subject
    msg.set_content(text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    try:
        if mode == "ssl":
            server = smtplib.SMTP_SSL(host, port, timeout=15)
        else:
            server = smtplib.SMTP(host, port, timeout=15)
        with server:
            if mode == "starttls":
                server.starttls()
            if user:
                server.login(user, password)
            server.send_message(msg)
        return True
    except Exception as e:
        print(f"email send failed: {type(e).__name__}", flush=True)
        return False

def send_email_async(to, subject, text, html_body=""):
    threading.Thread(target=send_email, args=(to, subject, text, html_body), daemon=True).start()

def normalize_email(raw):
    s = str(raw or "").strip().lower()
    return s if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", s) and len(s) <= 254 else None

def _code_hash(user_id, purpose, code):
    return sign_value(f"emailcode:{user_id}:{purpose}:{code}")

def create_and_send_code(user_id, email, purpose, lang):
    """ينشئ كودًا جديدًا (يبطل القديم) ويرسله. يرجع (ok, error_key)."""
    if not smtp_configured():
        return False, "email_not_active"
    now = datetime.now(timezone.utc)
    with closing(db()) as c:
        c.execute("BEGIN IMMEDIATE")
        last = c.execute("""SELECT created_at FROM email_codes WHERE user_id=? AND purpose=?
                            ORDER BY id DESC LIMIT 1""", (user_id, purpose)).fetchone()
        if last:
            age = (now - datetime.fromisoformat(last["created_at"])).total_seconds()
            if age < 60:
                c.rollback(); return False, "err_resend_wait"
        hour_ago = (now - timedelta(hours=1)).isoformat()
        n = c.execute("""SELECT COUNT(*) FROM email_codes WHERE user_id=? AND created_at>?""",
                      (user_id, hour_ago)).fetchone()[0]
        if n >= 5:
            c.rollback(); return False, "err_code_limit"
        code = f"{secrets.randbelow(1000000):06d}"
        c.execute("DELETE FROM email_codes WHERE user_id=? AND purpose=?", (user_id, purpose))
        c.execute("""INSERT INTO email_codes(user_id,purpose,code_hash,expires_at,attempts,created_at)
                     VALUES(?,?,?,?,0,?)""",
                  (user_id, purpose, _code_hash(user_id, purpose, code),
                   (now + timedelta(minutes=10)).isoformat(), now.isoformat()))
        c.commit()
    if purpose == "verify":
        subject = "كود تأكيد إيميلك في Sakr Store" if lang == "ar" else "Your Sakr Store email verification code"
        intro = "كود تأكيد حسابك في Sakr Store هو:" if lang == "ar" else "Your Sakr Store verification code is:"
    else:
        subject = "كود إعادة تعيين كلمة السر في Sakr Store" if lang == "ar" else "Your Sakr Store password reset code"
        intro = "كود إعادة تعيين كلمة السر في Sakr Store هو:" if lang == "ar" else "Your Sakr Store password reset code is:"
    note = ("الكود صالح لمدة 10 دقائق. لو ما طلبتش الكود ده تجاهل الرسالة."
            if lang == "ar" else "The code is valid for 10 minutes. If you did not request it, ignore this email.")
    text = f"{intro}\n\n{code}\n\n{note}\n{SITE_URL}"
    html_body = (f'<div dir="{"rtl" if lang=="ar" else "ltr"}" style="font-family:sans-serif">'
                 f'<p>{esc(intro)}</p><p style="font-size:32px;font-weight:bold;letter-spacing:6px">{code}</p>'
                 f'<p>{esc(note)}</p><p><a href="{SITE_URL}">Sakr Store</a></p></div>')
    if not send_email(email, subject, text, html_body):
        return False, "email_send_failed"
    return True, ""

def verify_email_code(user_id, purpose, code):
    """يتحقق من الكود؛ يرجع (ok, error_key). النجاح يستهلك الكود."""
    code = str(code or "").strip().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    with closing(db()) as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("""SELECT * FROM email_codes WHERE user_id=? AND purpose=?
                           ORDER BY id DESC LIMIT 1""", (user_id, purpose)).fetchone()
        if not row:
            c.rollback(); return False, "err_code"
        if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
            c.execute("DELETE FROM email_codes WHERE id=?", (row["id"],)); c.commit()
            return False, "err_code"
        if row["attempts"] >= 5:
            c.rollback(); return False, "err_code_attempts"
        if not hmac.compare_digest(_code_hash(user_id, purpose, code), row["code_hash"]):
            c.execute("UPDATE email_codes SET attempts=attempts+1 WHERE id=?", (row["id"],)); c.commit()
            return False, "err_code"
        cur = c.execute("DELETE FROM email_codes WHERE id=?", (row["id"],))
        if cur.rowcount != 1:
            c.rollback(); return False, "err_code"
        c.execute("DELETE FROM email_codes WHERE user_id=? AND purpose=?", (user_id, purpose))
        c.commit()
    return True, ""

def order_email_content(lang, code, name, gov, city, address, payment, lines,
                        subtotal, discount, coupon_code, shipping, total, status=None):
    """يبني (subject, text, html) لإيميل طلب جديد أو تغيير حالة."""
    items_txt = "\n".join(f"• {n} × {q} = {money(price*q, lang)}" for _, n, price, q in lines)
    items_html = "".join(
        f'<tr><td style="padding:6px;border-bottom:1px solid #eee">{esc(n)}</td>'
        f'<td style="padding:6px;border-bottom:1px solid #eee">{q}</td>'
        f'<td style="padding:6px;border-bottom:1px solid #eee">{money(price, lang)}</td>'
        f'<td style="padding:6px;border-bottom:1px solid #eee">{money(price*q, lang)}</td></tr>'
        for _, n, price, q in lines)
    if status:
        subject = (f"تحديث حالة طلبك {code} — {status_label(status, lang)}" if lang == "ar"
                   else f"Your order {code} update — {status_label(status, lang)}")
        head = (f"حالة طلبك {code} بقت: {status_label(status, lang)}" if lang == "ar"
                else f"Your order {code} is now: {status_label(status, lang)}")
    else:
        subject = f"تأكيد طلبك {code} في Sakr Store" if lang == "ar" else f"Your Sakr Store order {code} is confirmed"
        head = f"شكرًا {name}، استلمنا طلبك {code} ✅" if lang == "ar" else f"Thank you {name}, we received your order {code} ✅"
    disc_txt = (f"\n{t(lang,'coupon_discount')} ({coupon_code}): −{money(discount, lang)}" if discount else "")
    text = (f"{head}\n\n{t(lang,'products')}:\n{items_txt}\n\n"
            f"{t(lang,'subtotal')}: {money(subtotal, lang)}{disc_txt}\n"
            f"{t(lang,'shipping')}: {money(shipping, lang)}\n"
            f"{t(lang,'total')}: {money(total, lang)}\n"
            f"{t(lang,'payment_label')}: {pay_label(payment, lang)}\n"
            f"{t(lang,'address_label')}: {gov_label(gov, lang)} — {city} — {address}\n\n"
            f"{t(lang,'track')}: {SITE_URL}/track\n{t(lang,'account')}: {SITE_URL}/account")
    disc_html = (f'<p>{t(lang,"coupon_discount")} ({esc(coupon_code)}): −{money(discount, lang)}</p>' if discount else "")
    html_body = (f'<div dir="{"rtl" if lang=="ar" else "ltr"}" style="font-family:sans-serif;max-width:560px;margin:auto">'
                 f'<h2 style="color:#0b1020">🦅 Sakr Store</h2><p>{esc(head)}</p>'
                 f'<table style="width:100%;border-collapse:collapse">'
                 f'<tr><th style="text-align:start;padding:6px">{t(lang,"product")}</th>'
                 f'<th style="text-align:start;padding:6px">{t(lang,"qty")}</th>'
                 f'<th style="text-align:start;padding:6px">{t(lang,"price")}</th>'
                 f'<th style="text-align:start;padding:6px">{t(lang,"total")}</th></tr>{items_html}</table>'
                 f'<p>{t(lang,"subtotal")}: {money(subtotal, lang)}</p>{disc_html}'
                 f'<p>{t(lang,"shipping")}: {money(shipping, lang)}</p>'
                 f'<p><b>{t(lang,"total")}: {money(total, lang)}</b></p>'
                 f'<p>{t(lang,"payment_label")}: {esc(pay_label(payment, lang))}<br>'
                 f'{t(lang,"address_label")}: {esc(gov_label(gov, lang))} — {esc(city)} — {esc(address)}</p>'
                 f'<p><a href="{SITE_URL}/track">{t(lang,"track")}</a> • '
                 f'<a href="{SITE_URL}/account">{t(lang,"account")}</a></p></div>')
    return subject, text, html_body

def email_order_to_customer(user, lang, code, name, gov, city, address, payment, lines,
                            subtotal, discount, coupon_code, shipping, total, status=None):
    try:
        if not user or not user["email"] or not user["email_verified"]:
            return
    except Exception:
        return
    subject, text, html_body = order_email_content(
        lang, code, name, gov, city, address, payment, lines,
        subtotal, discount, coupon_code, shipping, total, status=status)
    send_email_async(user["email"], subject, text, html_body)



app = FastAPI(title="Online Store", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=500)
_login_attempts: dict[str, list[float]] = {}
_customer_login_attempts: dict[str, list[float]] = {}
_rate_buckets: dict[str, list[float]] = {}
_rate_lock = threading.Lock()
def rate_limited(key, limit, window=600):
    now = time.time()
    with _rate_lock:
        hits = [x for x in _rate_buckets.get(key, []) if now - x < window]
        if len(hits) >= limit:
            _rate_buckets[key] = hits
            return True
        hits.append(now); _rate_buckets[key] = hits
        if len(_rate_buckets) > 10000:
            _rate_buckets.clear()
        return False
def client_ip(request):
    return request.client.host if request.client else "?"

def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(db()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS governorates(name TEXT PRIMARY KEY, fee_cents INTEGER NOT NULL DEFAULT 5000, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
          category TEXT NOT NULL DEFAULT 'عام', price_cents INTEGER NOT NULL DEFAULT 0, stock INTEGER NOT NULL DEFAULT 0,
          published INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS product_images(id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
          filename TEXT NOT NULL, sort INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, customer_name TEXT NOT NULL,
          phone TEXT NOT NULL, governorate TEXT NOT NULL, city TEXT NOT NULL, address TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
          payment_method TEXT NOT NULL, subtotal_cents INTEGER NOT NULL, shipping_cents INTEGER NOT NULL, total_cents INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'new', stock_restored INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
          phone TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS coupons(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE,
          kind TEXT NOT NULL DEFAULT 'percent', value INTEGER NOT NULL DEFAULT 0,
          min_subtotal_cents INTEGER NOT NULL DEFAULT 0, expires_at TEXT NOT NULL DEFAULT '',
          max_uses INTEGER NOT NULL DEFAULT 0, used_count INTEGER NOT NULL DEFAULT 0,
          active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS email_codes(id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          purpose TEXT NOT NULL, code_hash TEXT NOT NULL, expires_at TEXT NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
          product_id INTEGER, product_name TEXT NOT NULL, unit_price_cents INTEGER NOT NULL, qty INTEGER NOT NULL);
        """)
        cols = [r[1] for r in c.execute("PRAGMA table_info(orders)")]
        if "user_id" not in cols:
            c.execute("ALTER TABLE orders ADD COLUMN user_id INTEGER REFERENCES users(id)")
        if "discount_cents" not in cols:
            c.execute("ALTER TABLE orders ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0")
        if "coupon_code" not in cols:
            c.execute("ALTER TABLE orders ADD COLUMN coupon_code TEXT NOT NULL DEFAULT ''")
        if "idempotency_key" not in cols:
            c.execute("ALTER TABLE orders ADD COLUMN idempotency_key TEXT NOT NULL DEFAULT ''")
        if "coupon_id" not in cols:
            c.execute("ALTER TABLE orders ADD COLUMN coupon_id INTEGER")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_idem ON orders(user_id,idempotency_key) WHERE idempotency_key<>''")
        ucols = [r[1] for r in c.execute("PRAGMA table_info(users)")]
        for col in ("governorate", "city", "address"):
            if col not in ucols:
                c.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
        if "email" not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN email TEXT")
        if "pending_email" not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN pending_email TEXT NOT NULL DEFAULT ''")
        if "email_verified" not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0")
        if "lang" not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN lang TEXT NOT NULL DEFAULT 'ar'")
        if "session_version" not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email) WHERE email IS NOT NULL AND email<>''")
        defaults = {"store_name": "Sakr Store", "vodafone_number": "", "instapay_number": "", "whatsapp_number": ""}
        for k, v in defaults.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        for g in GOVERNORATES:  # 50 ج.م قيمة افتراضية مؤقتة قابلة للتعديل من لوحة التحكم
            c.execute("INSERT OR IGNORE INTO governorates(name,fee_cents,active) VALUES(?,5000,1)", (g,))
        if c.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            cur = c.execute("""INSERT INTO products(name,description,category,price_cents,stock,published,created_at)
                VALUES(?,?,?,?,0,0,?)""",
                ("سلسلة (اسم مؤقت — مسودة)", "منتج تجريبي غير منشور. حدّد الاسم والسعر والمخزون من لوحة التحكم قبل النشر.",
                 "إكسسوارات", 0, datetime.now(timezone.utc).isoformat()))
            pid = cur.lastrowid
            for i, fn in enumerate(["seed-necklace-ivory.jpg", "seed-necklace-navy.jpg"]):
                if (UPLOAD_DIR / fn).exists():
                    c.execute("INSERT INTO product_images(product_id,filename,sort) VALUES(?,?,?)", (pid, fn, i))
        c.commit()

init_db()

def setting(c, key):
    r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r[0] if r else ""

def esc(x): return html.escape(str(x if x is not None else ""), quote=True)
def money(cents, lang="ar"):
    v = cents / 100
    cur = "EGP" if lang == "en" else "ج.م"
    return f"{v:,.0f} {cur}" if v == int(v) else f"{v:,.2f} {cur}"

def images_for(c, pid):
    return [r[0] for r in c.execute("SELECT filename FROM product_images WHERE product_id=? ORDER BY sort,id", (pid,))]

# ---------- حسابات العملاء ----------
def sign_value(msg): return hmac.new(SECRET_KEY.encode(), msg.encode(), hashlib.sha256).hexdigest()

def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
    return f"pbkdf2${salt}${digest}"

def verify_password(password, stored):
    try:
        _, salt, digest = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
        return hmac.compare_digest(calc, digest)
    except Exception:
        return False

def make_customer_session(user_id, version=0):
    exp = str(int(time.time()) + 60 * 60 * 24 * 30)
    return f"{exp}.{user_id}.{version}.{sign_value(f'customer:{exp}:{user_id}:{version}')}"

def current_user(request):
    v = request.cookies.get("customer_session", "")
    parts = v.split(".")
    if len(parts) != 4: return None
    exp, uid, ver, sig = parts
    if not (exp.isdigit() and uid.isdigit() and ver.isdigit() and int(exp) > time.time()): return None
    if not hmac.compare_digest(sig, sign_value(f"customer:{exp}:{uid}:{ver}")): return None
    with closing(db()) as c:
        u = c.execute("SELECT id,name,phone,governorate,city,address,email,pending_email,email_verified,lang,session_version FROM users WHERE id=?", (int(uid),)).fetchone()
    return u if u and u["session_version"] == int(ver) else None

def set_customer_cookie(response, user_id, version=0):
    response.set_cookie("customer_session", make_customer_session(user_id, version), httponly=True,
                        samesite="lax", secure=os.environ.get("COOKIE_SECURE", "") == "1",
                        max_age=60 * 60 * 24 * 30)

def safe_next(next_url):
    n = str(next_url or "/")
    if "\\" in n or any(ord(ch) < 32 for ch in n): return "/"
    return n if n.startswith("/") and not n.startswith("//") else "/"

def anon_csrf(request, response=None):
    token = request.cookies.get("csrf_token", "")
    if not token:
        token = secrets.token_hex(16)
        if response is not None:
            response.set_cookie("csrf_token", token, httponly=True, samesite="lax",
                                secure=os.environ.get("COOKIE_SECURE", "") == "1", max_age=60*60*12)
    return token

def check_anon_csrf(request, token):
    cookie = request.cookies.get("csrf_token", "")
    return bool(cookie) and hmac.compare_digest(str(token or ""), cookie)


def stock_badge(stock, lang="ar"):
    if stock <= 0: return f'<span class="badge badge-out">{t(lang,"out_stock")}</span>'
    if stock <= 3: return f'<span class="badge badge-low">{t(lang,"low_stock")}: {stock}</span>'
    return f'<span class="badge badge-in">{t(lang,"in_stock")}</span>'

def product_card(c, p, lang="ar"):
    imgs = images_for(c, p["id"])
    img = (f'<img src="/static/uploads/{esc(imgs[0])}" alt="{esc(p["name"])}" loading="lazy" decoding="async" width="600" height="440">'
           if imgs else '<div class="noimg" aria-hidden="true">🦅</div>')
    dis = "" if p["stock"] > 0 else "disabled"
    return f"""<div class="card"><div class="card-img">{img}{stock_badge(p['stock'], lang)}
    <button class="wish-btn" data-wish="{p['id']}" onclick="toggleWish({p['id']},this.dataset.n,{p['price_cents']},{p['stock']})" data-n="{esc(p['name'])}" aria-label="{t(lang,"wishlist")}">♡</button></div>
    <div class="p"><div class="muted">{esc(p['category'])}</div>
    <h3><a href="/product/{p['id']}">{esc(p['name'])}</a></h3>
    <div class="price">{money(p['price_cents'], lang)}</div>
    <button class="btn btn-block" {dis} onclick="addToCart({p['id']},this.dataset.n,{p['price_cents']},{p['stock']})" data-n="{esc(p['name'])}">{t(lang,'add_cart') if p['stock']>0 else t(lang,'out_stock')}</button>
    </div></div>"""

def status_timeline(status, lang="ar"):
    steps = [(k, t(lang, "tl_"+k)) for k in ("new","confirmed","shipped","delivered")]
    if status == "cancelled":
        return f'<div class="timeline"><div class="tl-step done"><span class="tl-dot">✕</span>{t(lang,"tl_cancelled")}</div></div>'
    idx = [k for k,_ in steps].index(status) if status in dict(steps) else 0
    return '<div class="timeline">' + "".join(
        f'<div class="tl-step {"done" if i<=idx else ""}"><span class="tl-dot">{"✓" if i<=idx else i+1}</span>{label}</div>'
        for i,(_,label) in enumerate(steps)) + '</div>'

def coupon_discount(coupon, subtotal):
    if coupon["kind"] == "percent":
        return min(subtotal, subtotal * min(max(coupon["value"], 0), 100) // 100)
    return min(subtotal, max(coupon["value"], 0))

def validate_coupon(c, code, subtotal, lang="ar"):
    """يرجع (coupon, discount, error)."""
    code = str(code or "").strip().upper()
    if not code: return None, 0, ""
    cp = c.execute("SELECT * FROM coupons WHERE code=?", (code,)).fetchone()
    if not cp or not cp["active"]: return None, 0, t(lang,"err_coupon_bad")
    if cp["expires_at"] and cp["expires_at"] < datetime.now(ZoneInfo("Africa/Cairo")).date().isoformat():
        return None, 0, t(lang,"err_coupon_expired")
    if subtotal < cp["min_subtotal_cents"]:
        return None, 0, t(lang,"err_coupon_min", amount=money(cp["min_subtotal_cents"], lang))
    if cp["max_uses"] and cp["used_count"] >= cp["max_uses"]:
        return None, 0, t(lang,"err_coupon_used")
    return cp, coupon_discount(cp, subtotal), ""


EYE_SVG = ('<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
           'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z"/>'
           '<circle cx="12" cy="12" r="3"/></svg>')
EYE_OFF_SVG = ('<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9.9 5.2A9.5 9.5 0 0 1 12 5c6.5 0 10 7 10 7a17.6 17.6 0 0 1-3.2 3.9M6.6 6.9A16.9 16.9 0 0 0 2 12s3.5 7 10 7c1.5 0 2.9-.4 4.1-1"/>'
               '<path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/><path d="m3 3 18 18"/></svg>')

def pw_field(lang, attrs):
    """حقل كلمة سر مخفي افتراضيًا مع زر عين للإظهار/الإخفاء."""
    show, hide = t(lang, "show_password"), t(lang, "hide_password")
    return (f'<span class="pw-wrap"><input type="password" {attrs}>'
            f'<button type="button" class="pw-toggle" aria-label="{show}" aria-pressed="false" '
            f'data-show="{show}" data-hide="{hide}">{EYE_SVG}</button></span>')


def layout(title, body, store="متجرنا", user=None, account=True, description="", lang="ar", next_path="/", extra_head="", og_image="", csrf=""):
    whatsapp = ""
    if account:
        try:
            with closing(db()) as c: whatsapp = setting(c, "whatsapp_number")
        except Exception: whatsapp = ""
    wa_digits = re.sub(r"\D", "", whatsapp or "")
    if wa_digits.startswith("0"): wa_digits = "20" + wa_digits[1:]
    wa_html = f'<a href="https://wa.me/{wa_digits}" target="_blank" rel="noopener">{t(lang,"whatsapp")}</a>' if wa_digits else ""
    desc = description or f"{store} — {t(lang,'desc_default')}"
    other = "en" if lang == "ar" else "ar"
    canon_path = next_path if next_path.startswith("/") else "/"
    canon = SITE_URL + canon_path
    sep = "&" if "?" in canon_path else "?"
    og_img = f'<meta property="og:image" content="{esc(og_image)}">' if og_image else ""
    return HTMLResponse(f"""<!doctype html><html lang="{lang}" dir="{"rtl" if lang=="ar" else "ltr"}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(title)} | {esc(store)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{esc(canon)}">{og_img}
<link rel="canonical" href="{esc(canon)}">
<link rel="alternate" hreflang="ar" href="{esc(SITE_URL + canon_path + sep + 'lang=ar')}">
<link rel="alternate" hreflang="en" href="{esc(SITE_URL + canon_path + sep + 'lang=en')}">
<link rel="alternate" hreflang="x-default" href="{esc(canon)}">{extra_head}
<meta name="theme-color" content="#0b1020">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><rect width=%22100%22 height=%22100%22 rx=%2222%22 fill=%22%230b1020%22/><text x=%2250%22 y=%2270%22 font-size=%2256%22 text-anchor=%22middle%22 fill=%22%23d4af37%22 font-family=%22sans-serif%22 font-weight=%22bold%22>S</text></svg>">
<title>{esc(title)} | {esc(store)}</title>
<style>
:root{{--bg:#0b1020;--bg2:#111830;--card:#ffffff;--ink:#141a2e;--muted:#6b7280;--gold:#d4af37;--gold2:#b8912a;--line:#e5e0d0}}
*{{box-sizing:border-box}}html,body{{overflow-x:clip}}body{{font-family:system-ui,-apple-system,'Segoe UI',Tahoma,sans-serif;margin:0;background:#f4f1e8;color:var(--ink)}}img{{max-width:100%}}
a{{color:var(--gold2)}}header{{background:linear-gradient(120deg,var(--bg),var(--bg2));color:#fff;padding:10px 18px;display:flex;gap:10px 18px;align-items:center;flex-wrap:wrap;position:sticky;top:0;z-index:20;box-shadow:0 4px 18px rgba(0,0,0,.25);border-bottom:2px solid var(--gold)}}
header nav{{flex:1;display:flex;gap:4px 14px;align-items:center;justify-content:center;flex-wrap:wrap}}
header nav a{{display:inline-flex;align-items:center;gap:6px;min-height:42px;padding:8px 6px;white-space:nowrap}}
header a.register-btn{{background:linear-gradient(135deg,var(--gold),var(--gold2));color:#141a2e;font-weight:900;border-radius:999px;padding:9px 17px;box-shadow:0 3px 12px rgba(212,175,55,.4)}}
header a.register-btn:hover{{color:#141a2e;filter:brightness(1.08)}}header a.register-btn svg{{flex:none}}
header a.lang-btn{{border:1px solid var(--gold);border-radius:999px;padding:8px 14px}}
header .logout-form{{display:inline-flex;margin:0}}header .logout-btn{{background:none;border:0;color:#f5edd3;font:inherit;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;min-height:42px;padding:8px 6px;white-space:nowrap}}
header .logout-btn:hover{{color:var(--gold)}}
header a{{color:#f5edd3;text-decoration:none;font-weight:600}}header a:hover{{color:var(--gold)}}
header .brand{{font-size:23px;font-weight:900;letter-spacing:.5px;color:#fff;white-space:nowrap;display:inline-flex;align-items:center;min-height:42px}}
header .brand .falcon{{color:var(--gold)}}
main{{max-width:1150px;margin:auto;padding:22px 16px 70px}}
.hero{{background:radial-gradient(900px 380px at 85% -10%,#2a3560 0,var(--bg) 55%);color:#fff;border-radius:22px;padding:44px 30px;margin-bottom:24px;border:1px solid #26305a;position:relative;overflow:hidden}}
.hero h1{{font-size:clamp(30px,6vw,52px);margin:0 0 10px;font-weight:900}}.hero h1 .gold{{color:var(--gold)}}
.hero p{{color:#cbd3ee;font-size:18px;max-width:560px;line-height:1.8;margin:0 0 20px}}
.hero .perks{{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}}
.hero .perk{{background:rgba(255,255,255,.08);border:1px solid rgba(212,175,55,.45);color:#f5edd3;padding:7px 14px;border-radius:999px;font-size:14px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(230px,100%),1fr));gap:18px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:18px;overflow:hidden;transition:transform .18s,box-shadow .18s;display:flex;flex-direction:column}}
.card:hover{{transform:translateY(-5px);box-shadow:0 14px 30px rgba(11,16,32,.16)}}
.card-img{{position:relative}}.card img{{width:100%;height:220px;object-fit:cover;display:block;background:#e8e4d8}}
.noimg{{height:220px;display:flex;align-items:center;justify-content:center;font-size:74px;background:linear-gradient(140deg,var(--bg2),#232d55)}}
.card .p{{padding:15px;display:flex;flex-direction:column;gap:7px;flex:1}}.card h3{{margin:0;font-size:19px}}.card h3 a{{color:var(--ink);text-decoration:none}}
.card h3 a:hover{{color:var(--gold2)}}.price{{font-weight:900;font-size:21px;color:var(--bg)}}
.muted{{color:var(--muted)}}.badge{{position:absolute;top:12px;inset-inline-start:12px;padding:4px 11px;border-radius:999px;font-size:13px;font-weight:800;z-index:2}}
.badge-in{{background:#dcfce7;color:#166534}}.badge-low{{background:#fef3c7;color:#92400e}}.badge-out{{background:#fee2e2;color:#991b1b}}
.wish-btn{{position:absolute;top:10px;inset-inline-end:10px;width:40px;height:40px;border-radius:50%;border:1px solid var(--line);background:rgba(255,255,255,.94);font-size:20px;cursor:pointer;color:#9ca3af;z-index:2;line-height:1}}
.wish-btn.active{{color:#dc2626;border-color:#fecaca}}
.btn{{display:inline-block;background:linear-gradient(135deg,var(--gold),var(--gold2));color:#141a2e;border:0;padding:11px 20px;border-radius:12px;cursor:pointer;text-decoration:none;font-size:16px;font-weight:800;text-align:center}}
.btn:hover{{filter:brightness(1.07)}}.btn2{{background:var(--bg);color:#f5edd3}}.btn-block{{width:100%;margin-top:auto}}
.btn:disabled{{opacity:.45;cursor:not-allowed;filter:grayscale(.4)}}
input,select,textarea{{width:100%;padding:11px;border:1px solid #d6d0bd;border-radius:11px;font-size:16px;background:#fff;color:var(--ink)}}
input:focus,select:focus,textarea:focus{{outline:2px solid var(--gold);border-color:transparent}}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{{outline:3px solid var(--gold);outline-offset:2px}}
.skip-link{{position:absolute;inset-inline-start:12px;top:-60px;background:var(--gold);color:#141a2e;padding:10px 16px;border-radius:0 0 12px 12px;font-weight:800;z-index:100;transition:top .15s}}
.skip-link:focus{{top:0}}
@media(prefers-reduced-motion:reduce){{*,*:before,*:after{{transition:none!important;animation:none!important}}.card:hover{{transform:none}}}}
label{{display:block;margin:12px 0 5px;font-weight:700}}
.pw-wrap{{position:relative;display:block}}.pw-wrap input{{padding-inline-end:50px}}
.pw-toggle{{position:absolute;inset-inline-end:5px;top:50%;transform:translateY(-50%);width:40px;height:40px;border:0;border-radius:9px;background:transparent;color:var(--muted);cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0}}
.pw-toggle:hover{{color:var(--ink);background:#f4f1e8}}
.box{{background:#fff;border:1px solid var(--line);border-radius:16px;padding:19px;margin:14px 0;box-shadow:0 2px 10px rgba(11,16,32,.05);overflow-x:auto;overflow-wrap:break-word}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:9px;border-bottom:1px solid #eee7d5;text-align:start;vertical-align:top;overflow-wrap:break-word}}
td button{{min-width:40px;min-height:40px;padding:6px 12px;border:1px solid #d6d0bd;border-radius:9px;background:#fff;cursor:pointer;font-size:16px;font-weight:700}}
.chip{{display:inline-flex;align-items:center;min-height:42px;padding:9px 15px;border:1px solid #d6d0bd;border-radius:999px;margin:3px;text-decoration:none;color:var(--ink);background:#fff;font-weight:600}}
.chip:hover,.chip.on{{background:var(--bg);color:var(--gold);border-color:var(--bg)}}
.err{{background:#fef2f2;border:1px solid #fecaca;padding:12px;border-radius:11px}}.ok{{background:#f0fdf4;border:1px solid #bbf7d0;padding:12px;border-radius:11px}}
.gallery img{{width:100%;max-height:520px;object-fit:cover;border-radius:18px}}.thumbs img{{width:80px;height:80px;object-fit:cover;border-radius:9px;cursor:pointer;margin:4px}}
.toolbar{{display:flex;gap:9px;flex-wrap:wrap;align-items:center;margin:14px 0}}.toolbar form{{display:flex;gap:8px;flex:1;min-width:0;flex-wrap:wrap;align-items:center}}
.toolbar input[name=q]{{flex:1 1 170px;min-width:0;width:auto}}
.toolbar select{{width:auto;flex:0 1 auto;max-width:100%;min-width:0}}.toolbar label.check{{display:flex;gap:7px;align-items:center;margin:0;font-weight:600;white-space:nowrap;min-height:42px}}
.toolbar label.check input{{width:20px;height:20px;flex:none;accent-color:var(--gold2)}}input[type=checkbox],input[type=radio]{{width:20px;height:20px;accent-color:var(--gold2);vertical-align:middle}}
.qty-row{{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:14px 0}}.qty-row input{{width:90px;text-align:center}}
.stats{{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(200px,100%),1fr));gap:14px;margin:14px 0}}
.stat{{background:linear-gradient(140deg,var(--bg),var(--bg2));color:#fff;border-radius:16px;padding:18px;border:1px solid #26305a}}
.stat .num{{font-size:27px;font-weight:900;color:var(--gold)}}.stat .lbl{{color:#cbd3ee;margin-top:4px}}
.timeline{{display:flex;gap:0;margin:18px 0;flex-wrap:wrap}}
.tl-step{{flex:1 1 72px;min-width:0;text-align:center;color:#9ca3af;font-size:14px;position:relative;padding-top:4px}}
.tl-step:before{{content:"";position:absolute;top:17px;inset-inline-start:-50%;width:100%;height:3px;background:#e5e0d0;z-index:0}}
.tl-step:first-child:before{{display:none}}.tl-step.done{{color:var(--ink);font-weight:700}}
.tl-step.done:before{{background:var(--gold)}}
.tl-dot{{display:flex;width:34px;height:34px;margin:0 auto 7px;border-radius:50%;background:#e5e0d0;color:#6b7280;align-items:center;justify-content:center;position:relative;z-index:1;font-weight:800}}
.tl-step.done .tl-dot{{background:var(--gold);color:#141a2e}}
footer{{background:var(--bg);color:#cbd3ee;margin-top:40px;border-top:2px solid var(--gold)}}
.footer-in{{max-width:1150px;margin:auto;padding:34px 16px;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:24px}}
footer h4{{color:var(--gold);margin:0 0 10px}}footer a{{color:#f5edd3;text-decoration:none;display:flex;align-items:center;min-height:38px;margin:2px 0}}footer a:hover{{color:var(--gold)}}
.footer-bottom{{text-align:center;padding:14px;border-top:1px solid #26305a;font-size:14px}}
#toast{{position:fixed;bottom:84px;left:50%;right:auto;transform:translate(-50%,20px);background:var(--bg);color:#f5edd3;border:1px solid var(--gold);padding:12px 22px;border-radius:13px;font-weight:700;opacity:0;pointer-events:none;transition:.25s;z-index:60;box-shadow:0 10px 26px rgba(0,0,0,.3);max-width:92vw;text-align:center}}
#toast.show{{opacity:1;transform:translate(-50%,0)}}
#mobileCartBar{{display:none}}
@media(min-width:701px){{#mobileCartBar{{display:none!important}}}}
@media(max-width:900px){{header{{flex-direction:column;gap:0;padding:8px 12px 6px}}header .brand{{justify-content:center;min-height:38px}}
header nav{{width:100%}}}}
@media(max-width:700px){{.card img,.noimg{{height:175px}}
header .brand{{font-size:20px}}
header nav{{gap:0 7px}}header nav a{{padding:6px 3px;font-size:14.5px;min-height:40px}}header .logout-btn{{padding:6px 3px;font-size:14.5px;min-height:40px}}
header a.register-btn{{padding:7px 13px}}header a.lang-btn{{padding:6px 11px}}
.hero{{padding:28px 18px}}.hero p{{font-size:16px}}main{{padding:18px 12px 110px}}
.box{{padding:15px 13px}}table{{font-size:14.5px}}td,th{{padding:7px 4px}}td button{{min-width:36px;min-height:38px;padding:5px 9px}}
.toolbar input[name=q]{{flex-basis:100%}}.toolbar select{{flex:1 1 130px}}
footer{{padding-bottom:86px}}
#mobileCartBar{{display:flex;position:fixed;bottom:0;left:0;right:0;width:100%;background:var(--bg);border-top:2px solid var(--gold);padding:11px 14px calc(11px + env(safe-area-inset-bottom));z-index:50;align-items:center;gap:10px;color:#f5edd3}}
#mobileCartBar span{{white-space:nowrap;font-weight:700}}
#mobileCartBar .btn{{flex:1;min-width:0;padding-inline:10px}}#toast{{bottom:150px}}}}
</style></head><body>
<a class="skip-link" href="#main">{t(lang,'skip_to_content')}</a>
<header><a class="brand" href="/"><span class="falcon">🦅</span> {esc(store)}</a><nav><a href="/">{t(lang,'home')}</a><a href="/wishlist">{t(lang,'wishlist')}</a><a href="/track">{t(lang,'track')}</a>
{('<a href="/account">'+t(lang,'account')+' ('+esc(user['name'].split()[0])+')</a><form method="post" action="/logout" class="logout-form"><input type="hidden" name="csrf" value="'+esc(csrf)+'"><button class="logout-btn">'+t(lang,'logout')+'</button></form>' if user else '<a href="/login">'+t(lang,'login')+'</a><a class="register-btn" href="/register"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="9" cy="8" r="3.6"/><path d="M3.5 19c.7-3 2.8-4.5 5.5-4.5S13.8 16 14.5 19"/><path d="M18.5 8v6M15.5 11h6"/></svg>'+t(lang,'register')+'</a>') if account else ''}
<a href="/cart">{t(lang,'cart')} (<span id="cartCount">0</span>)</a>
<a class="lang-btn" href="/lang/{other}?next={quote(next_path)}">{'English' if lang=='ar' else 'العربية'}</a></nav></header>
<script>
const CART_KEY='store_cart_v1', WISH_KEY='store_wishlist_v1';
function escHtml(x){{return String(x??'').replace(/[&<>"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]))}}
function toast(msg){{let t=document.getElementById('toast');if(!t)return;t.textContent=msg;t.classList.add('show');
  clearTimeout(t._h);t._h=setTimeout(()=>t.classList.remove('show'),2600)}}
function getCart(){{try{{let c=JSON.parse(localStorage.getItem(CART_KEY));return Array.isArray(c)?c.filter(i=>i&&i.id&&i.qty>0):[]}}catch(e){{return[]}}}}
function setCart(c){{localStorage.setItem(CART_KEY,JSON.stringify(c));updateCount()}}
function updateCount(){{let n=getCart().reduce((s,i)=>s+(+i.qty||0),0);
  let el=document.getElementById('cartCount');if(el)el.textContent=n;
  let bar=document.getElementById('mobileCartBar');
  if(bar){{bar.style.display=n?'flex':'none';
    document.getElementById('mobileCartTxt').textContent='{t(lang,'cart')}: '+n+' {t(lang,'cart_items')}';}}}}
function addToCart(id,name,price,stock,qty){{qty=Math.max(1,+qty||1);let c=getCart();let f=c.find(i=>i.id===id);
  let want=(f?f.qty:0)+qty;
  if(stock!==undefined&&stock!==null&&want>stock){{toast('{t(lang,'toast_max_qty')}');want=stock;if(want<1)return}}
  if(f){{f.qty=want;f.name=name;f.price=price;if(stock!==undefined)f.stock=stock}}
  else c.push({{id,name,price,stock,qty:want}});
  setCart(c);toast('{t(lang,'toast_added')}')}}
async function refreshCart(){{let c=getCart();if(!c.length)return c;
  try{{let r=await fetch('/api/cart/check',{{method:'POST',headers:{{'Content-Type':'application/json'}},
    body:JSON.stringify({{items:c.map(i=>({{product_id:i.id,qty:i.qty}}))}})}});
    if(!r.ok)return c;let j=await r.json();setCart(j.items);return j.items}}catch(e){{return c}}}}
function getWish(){{try{{let w=JSON.parse(localStorage.getItem(WISH_KEY));return Array.isArray(w)?w:[]}}catch(e){{return[]}}}}
function setWish(w){{localStorage.setItem(WISH_KEY,JSON.stringify(w));paintWish()}}
function paintWish(){{let ids=new Set(getWish().map(i=>i.id));
  document.querySelectorAll('[data-wish]').forEach(b=>{{let on=ids.has(+b.dataset.wish);
    b.classList.toggle('active',on);b.textContent=on?'♥':'♡'}})}}
function toggleWish(id,name,price,stock){{let w=getWish();let i=w.findIndex(x=>x.id===id);
  if(i>=0){{w.splice(i,1);toast('{t(lang,'toast_wish_remove')}')}}else{{w.push({{id,name,price,stock}});toast('{t(lang,'toast_wish_add')}')}}
  setWish(w)}}
document.addEventListener('click',e=>{{let b=e.target.closest('.pw-toggle');if(!b)return;let i=b.parentElement.querySelector('input');let show=i.type==='password';i.type=show?'text':'password';b.setAttribute('aria-pressed',show);b.setAttribute('aria-label',show?b.dataset.hide:b.dataset.show);b.innerHTML=show?'{EYE_OFF_SVG}':'{EYE_SVG}';i.focus()}});
updateCount();
document.addEventListener('DOMContentLoaded',()=>{{updateCount();paintWish()}});
</script><main id="main">{body}</main>
<footer><div class="footer-in">
<div><h4>🦅 {esc(store)}</h4><p>{t(lang,'footer_about')}</p></div>
<div><h4>{t(lang,'quick_links')}</h4><a href="/">{t(lang,'products')}</a><a href="/wishlist">{t(lang,'wishlist')}</a><a href="/cart">{t(lang,'cart')}</a><a href="/track">{t(lang,'track')}</a><a href="/account">{t(lang,'account')}</a></div>
<div><h4>{t(lang,'pay_delivery')}</h4><p>{t(lang,'footer_perks')}</p></div>
<div><h4>{t(lang,'contact')}</h4>{wa_html or '<p>'+t(lang,'contact_fallback')+'</p>'}</div>
</div><div class="footer-bottom">© {esc(store)} — {t(lang,'rights')}</div></footer>
<div id="mobileCartBar"><span id="mobileCartTxt"></span><a class="btn" href="/cart">{t(lang,'see_cart_order')}</a></div>
<div id="toast" role="status" aria-live="polite"></div>
</body></html>""")


def page(request, title, body, store, user=None, **kw):
    token = request.cookies.get("csrf_token", "") or secrets.token_hex(16)
    resp = layout(title, body, store, user=user, lang=lang_of(request),
                  next_path=str(request.url.path), csrf=token, **kw)
    if not request.cookies.get("csrf_token"):
        resp.set_cookie("csrf_token", token, httponly=True, samesite="lax",
                        secure=os.environ.get("COOKIE_SECURE", "") == "1", max_age=60*60*12)
    return resp

@app.get("/lang/{code}")
def set_lang(request: Request, code: str, next: str = "/"):
    lang = code if code in ("ar", "en") else "ar"
    resp = RedirectResponse(safe_next(next), status_code=303)
    resp.set_cookie("lang", lang, httponly=False, samesite="lax",
                    secure=os.environ.get("COOKIE_SECURE", "") == "1", max_age=60*60*24*365)
    user = current_user(request)
    if user:
        with closing(db()) as c:
            c.execute("UPDATE users SET lang=? WHERE id=?", (lang, user["id"])); c.commit()
    return resp

@app.middleware("http")
async def headers(request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin", "")
        host = request.headers.get("host", "")
        if origin and host and origin.split("://", 1)[-1].split("/")[0] != host:
            return JSONResponse({"detail": "CSRF"}, status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "CSRF"}, status_code=403)
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "same-origin"
    r.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; "
        "form-action 'self'; base-uri 'self'; frame-ancestors 'none'; object-src 'none'")
    r.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
    if os.environ.get("COOKIE_SECURE", "") == "1":
        r.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith(("/admin", "/account", "/checkout", "/login", "/register", "/verify-email", "/forgot-password", "/reset-password")):
        r.headers["Cache-Control"] = "no-store"
    return r

@app.get("/static/uploads/{filename}")
def uploaded(filename: str):
    name = Path(filename).name
    path = UPLOAD_DIR / name
    if name != filename or not path.is_file():
        return JSONResponse({"detail": "not found"}, status_code=404)
    return FileResponse(path, headers={"Cache-Control": "public, max-age=604800, immutable"})

@app.get("/")
def home(request: Request, q: str = "", cat: str = "", sort: str = "new", available: str = ""):
    lang = lang_of(request)
    with closing(db()) as c:
        store = setting(c, "store_name")
        cats = [r[0] for r in c.execute("SELECT DISTINCT category FROM products WHERE published=1 ORDER BY category")]
        names = [r[0] for r in c.execute("SELECT name FROM products WHERE published=1 ORDER BY name")]
        sql = "SELECT * FROM products WHERE published=1"; args = []
        if q.strip():
            like = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            sql += " AND (name LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')"; args += [like, like]
        if cat.strip(): sql += " AND category=?"; args.append(cat.strip())
        if available == "1": sql += " AND stock>0"
        order = {"new": "id DESC", "price_asc": "price_cents ASC, id DESC",
                 "price_desc": "price_cents DESC, id DESC",
                 "available": "(stock>0) DESC, id DESC"}.get(sort, "id DESC")
        rows = c.execute(sql + f" ORDER BY {order}", args).fetchall()
        cards = "".join(product_card(c, p, lang) for p in rows)
        def chip(label, href, on=False):
            return f'<a class="chip {"on" if on else ""}" href="{href}">{esc(label)}</a>'
        chips = chip(t(lang,"all"), "/", not cat) + "".join(
            chip(x, f"/?cat={quote(x)}&sort={esc(sort)}&available={esc(available)}", cat == x) for x in cats)
        sort_opts = "".join(f'<option value="{k}" {"selected" if sort==k else ""}>{v}</option>' for k, v in
                            [("new",t(lang,"sort_new")),("price_asc",t(lang,"sort_price_asc")),("price_desc",t(lang,"sort_price_desc")),("available",t(lang,"sort_available"))])
        datalist = "".join(f'<option value="{esc(n)}">' for n in names)
        hero = "" if (q or cat) else f"""<section class="hero"><h1>{t(lang,'hero_title')} <span class="gold">{esc(store)}</span> 🦅</h1>
        <p>{t(lang,'hero_text')}</p>
        <a class="btn" href="#products">{t(lang,'shop_now')}</a>
        <div class="perks"><span class="perk">{t(lang,'perk_cod')}</span><span class="perk">{t(lang,'perk_delivery')}</span><span class="perk">{t(lang,'perk_track')}</span></div></section>"""
        body = f"""{hero}<h2 id="products">{t(lang,"products")}</h2>
        <div class="toolbar"><form method="get">
        <input name="q" list="suggest" value="{esc(q)}" placeholder="{t(lang,"search_ph")}"><datalist id="suggest">{datalist}</datalist>
        <input type="hidden" name="cat" value="{esc(cat)}">
        <select name="sort" onchange="this.form.submit()" aria-label="{t(lang,"sort")}">{sort_opts}</select>
        <label class="check"><input type="checkbox" name="available" value="1" {'checked' if available=='1' else ''} onchange="this.form.submit()"> {t(lang,'available_only')}</label>
        <button class="btn">{t(lang,"search")}</button></form></div>
        <div style="margin:6px 0 16px">{chips}</div>
        {'<div class="grid">'+cards+'</div>' if cards else '<div class="box">'+t(lang,'no_products')+'</div>'}"""
        ld = {"@context": "https://schema.org", "@type": "OnlineStore", "name": store,
              "url": SITE_URL, "inLanguage": ["ar", "en"]}
        ld_html = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>"
        return page(request, t(lang,"home"), body, store, user=current_user(request), extra_head=ld_html)

@app.get("/product/{pid}")
def product_page(request: Request, pid: int):
    lang = lang_of(request)
    with closing(db()) as c:
        store = setting(c, "store_name")
        p = c.execute("SELECT * FROM products WHERE id=? AND published=1", (pid,)).fetchone()
        if not p: return page(request, t(lang,"not_found"), f'<div class="box">{t(lang,"product_gone")}</div>', store, user=current_user(request))
        imgs = images_for(c, pid)
        main_img = (f'<img id="mainImg" src="/static/uploads/{esc(imgs[0])}" alt="{esc(p["name"])}" fetchpriority="high" decoding="async">'
                    if imgs else '<div class="noimg" style="border-radius:18px">🦅</div>')
        thumbs = "".join(f'<img src="/static/uploads/{esc(i)}" alt="{esc(p["name"])}" loading="lazy" decoding="async" width="80" height="80" onclick="document.getElementById(\'mainImg\').src=this.src">' for i in imgs)
        related = c.execute("""SELECT * FROM products WHERE published=1 AND category=? AND id<>?
                               ORDER BY (stock>0) DESC, id DESC LIMIT 4""", (p["category"], pid)).fetchall()
        related_html = (f'<h2>{t(lang,"related")}</h2><div class="grid">' +
                        "".join(product_card(c, r, lang) for r in related) + '</div>') if related else ""
        dis = "" if p["stock"] > 0 else "disabled"
        body = f"""<div class="gallery" style="position:relative">{main_img}{stock_badge(p['stock'], lang)}
        <button class="wish-btn" data-wish="{p['id']}" onclick="toggleWish({p['id']},this.dataset.n,{p['price_cents']},{p['stock']})" data-n="{esc(p['name'])}" aria-label="{t(lang,"wishlist")}">♡</button>
        <div class="thumbs">{thumbs}</div></div>
        <h1>{esc(p['name'])}</h1><div class="muted">{esc(p['category'])} • {t(lang,'available_n')+': '+str(p['stock']) if p['stock']>0 else t(lang,'out_stock')}</div>
        <div class="price" style="font-size:30px;margin:10px 0">{money(p['price_cents'], lang)}</div>
        <p style="line-height:1.9">{esc(p['description'])}</p>
        <div class="qty-row"><label style="margin:0">{t(lang,"qty")}</label>
        <input type="number" id="qty" value="1" min="1" max="{max(p['stock'],1)}">
        <button class="btn" {dis} onclick="addToCart({p['id']},this.dataset.n,{p['price_cents']},{p['stock']},document.getElementById('qty').value)" data-n="{esc(p['name'])}">{t(lang,'add_cart') if p['stock']>0 else t(lang,'out_stock')}</button>
        <a class="btn btn2" href="/cart">{t(lang,"go_cart")}</a></div>
        <div class="box">{t(lang,"cod_delivery_note")}</div>
        {related_html}"""
        ld = {"@context": "https://schema.org", "@type": "Product", "name": p["name"],
              "description": p["description"] or p["name"], "category": p["category"],
              "url": f"{SITE_URL}/product/{pid}",
              "offers": {"@type": "Offer", "priceCurrency": "EGP",
                         "price": f"{p['price_cents']/100:.2f}",
                         "availability": "https://schema.org/InStock" if p["stock"] > 0 else "https://schema.org/OutOfStock",
                         "url": f"{SITE_URL}/product/{pid}"}}
        if imgs: ld["image"] = f"{SITE_URL}/static/uploads/{imgs[0]}"
        ld_html = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>"
        return page(request, p["name"], body, store, user=current_user(request),
                      description=(p["description"][:150] or f"{p['name']} — {money(p['price_cents'], lang)}"),
                      extra_head=ld_html,
                      og_image=(f"{SITE_URL}/static/uploads/{imgs[0]}" if imgs else ""))

@app.get("/wishlist")
def wishlist_page(request: Request):
    lang = lang_of(request)
    with closing(db()) as c: store = setting(c, "store_name")
    L = {k: t(lang, k) for k in ("wish_empty","product","price","status","in_stock","out_stock","move_cart","delete")}
    cur = "EGP" if lang == "en" else "ج.م"; loc = "en-US" if lang == "en" else "ar-EG"
    body = f"""<h1>{t(lang,'wishlist')} ♥</h1><div id="wishBox" class="box">{t(lang,'loading')}</div>
    <script>const L={json.dumps(L, ensure_ascii=False)};const CUR='{cur}',LOC='{loc}';</script>
    <script>
    function fmt(c){{let v=c/100;return (v%1?v.toFixed(2):v.toLocaleString(LOC))+' '+CUR}}""" + """
    async function renderWish(){
      let w=getWish();let box=document.getElementById('wishBox');
      if(!w.length){box.innerHTML=L.wish_empty;return}
      try{let r=await fetch('/api/cart/check',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({items:w.map(i=>({product_id:i.id,qty:1}))})});
        if(r.ok){let fresh=(await r.json()).items;let byId={};fresh.forEach(i=>byId[i.id]=i);
          w=w.map(i=>byId[i.id]?{id:i.id,name:byId[i.id].name,price:byId[i.id].price,stock:byId[i.id].stock}:{...i,stock:0});
          localStorage.setItem(WISH_KEY,JSON.stringify(w))}}catch(e){}
      box.innerHTML='<table><tr><th>'+L.product+'</th><th>'+L.price+'</th><th>'+L.status+'</th><th></th></tr>'+w.map((i,idx)=>
        `<tr><td><a href="/product/${i.id}">${escHtml(i.name)}</a></td><td>${fmt(i.price)}</td>
         <td>${i.stock>0?L.in_stock:L.out_stock}</td>
         <td><button class="btn" ${i.stock>0?'':'disabled'} onclick="moveToCart(${idx})">${L.move_cart}</button>
         <button class="btn btn2" onclick="removeWish(${idx})">${L.delete}</button></td></tr>`).join('')+'</table>'}
    function moveToCart(idx){let w=getWish();let i=w[idx];addToCart(i.id,i.name,i.price,i.stock,1)}
    function removeWish(idx){let w=getWish();w.splice(idx,1);setWish(w);renderWish()}
    renderWish();
    </script>"""
    return page(request, t(lang,"wishlist"), body, store, user=current_user(request))

@app.get("/cart")
def cart_page(request: Request):
    lang = lang_of(request)
    with closing(db()) as c: store = setting(c, "store_name")
    L = {k: t(lang, k) for k in ("cart_empty","see_products","product","price","qty","total","total_before_shipping","delete","toast_max_qty")}
    L["toast_max_qty"] = t(lang, "toast_max_qty")
    cur = "EGP" if lang == "en" else "ج.م"; loc = "en-US" if lang == "en" else "ar-EG"
    body = f"""<h1>{t(lang,'cart_title')}</h1><div id="cartBox" class="box">{t(lang,'loading_cart')}</div>
    <a class="btn" id="checkoutBtn" href="/checkout">{t(lang,'checkout')}</a> <a class="btn btn2" href="/">{t(lang,'continue')}</a>
    <script>const L={json.dumps(L, ensure_ascii=False)};const CUR='{cur}',LOC='{loc}';</script>
    <script>
    function fmt(c){{let v=c/100;return (v%1?v.toFixed(2):v.toLocaleString(LOC))+' '+CUR}}""" + """
    function render(){let c=getCart();let box=document.getElementById('cartBox');
      let btn=document.getElementById('checkoutBtn');
      if(!c.length){box.innerHTML=L.cart_empty+' <a href="/">'+L.see_products+'</a>';
        btn.style.opacity=.5;btn.style.pointerEvents='none';return}
      btn.style.opacity=1;btn.style.pointerEvents='auto';
      let total=0;let rows=c.map((i,idx)=>{total+=i.price*i.qty;return `<tr><td>${escHtml(i.name)}</td><td>${fmt(i.price)}</td>
      <td><button onclick="chg(${idx},-1)">−</button> ${i.qty} <button onclick="chg(${idx},1)">+</button></td><td>${fmt(i.price*i.qty)}</td>
      <td><button onclick="del(${idx})">${L.delete}</button></td></tr>`}).join('');
      box.innerHTML=`<table><tr><th>${L.product}</th><th>${L.price}</th><th>${L.qty}</th><th>${L.total}</th><th></th></tr>${rows}</table><h3>${L.total_before_shipping}: ${fmt(total)}</h3>`}
    function chg(i,d){let c=getCart();c[i].qty+=d;
      if(c[i].stock&&c[i].qty>c[i].stock){c[i].qty=c[i].stock;toast(L.toast_max_qty)}
      if(c[i].qty<1)c.splice(i,1);setCart(c);render()}
    function del(i){let c=getCart();c.splice(i,1);setCart(c);render()}
    refreshCart().then(render);
    </script>"""
    return page(request, t(lang,"cart"), body, store, user=current_user(request))

@app.get("/checkout")
def checkout_page(request: Request):
    lang = lang_of(request)
    user = current_user(request)
    if not user:
        return RedirectResponse("/login?next=/checkout", status_code=303)
    with closing(db()) as c:
        store = setting(c, "store_name")
        govs = c.execute("SELECT name,fee_cents FROM governorates WHERE active=1 ORDER BY name").fetchall()
        vf, ip = setting(c, "vodafone_number"), setting(c, "instapay_number")
    options = "".join(f'<option value="{esc(g["name"])}" data-fee="{g["fee_cents"]}" {"selected" if user["governorate"]==g["name"] else ""}>{esc(gov_label(g["name"], lang))} — {t(lang,"shipping")} {money(g["fee_cents"], lang)}</option>' for g in govs)
    vf_html = f'<div class="box" id="vfBox" style="display:none">{t(lang,"transfer_vodafone")} <b dir="ltr">{esc(vf)}</b> {t(lang,"then_confirm")}</div>' if vf else ""
    ip_html = f'<div class="box" id="ipBox" style="display:none">{t(lang,"transfer_instapay")} <b dir="ltr">{esc(ip)}</b> {t(lang,"then_confirm")}</div>' if ip else ""
    L = {k: t(lang, k) for k in ("subtotal","coupon_discount","shipping","total","cart_empty","back_store","coupon_applied","coupon_bad","problem")}
    cur = "EGP" if lang == "en" else "ج.م"; loc = "en-US" if lang == "en" else "ar-EG"
    body = f"""<h1>{t(lang,'checkout')}</h1><div id="summary" class="box"></div>
    <form id="f" class="box">
    <label>{t(lang,"full_name")} *</label><input name="customer_name" required minlength="2" maxlength="100" value="{esc(user['name'])}">
    <label>{t(lang,"mobile")} *</label><input name="phone" required inputmode="tel" placeholder="01xxxxxxxxx" value="{esc(user['phone'])}">
    <label>{t(lang,"governorate")} *</label><select name="governorate" id="gov" required><option value="">{t(lang,"choose_gov")}</option>{options}</select>
    <label>{t(lang,"city")} *</label><input name="city" required maxlength="100" value="{esc(user['city'])}">
    <label>{t(lang,"address")} *</label><textarea name="address" required maxlength="300">{esc(user['address'])}</textarea>
    <label>{t(lang,"coupon_opt")}</label>
    <div style="display:flex;gap:8px"><input name="coupon_code" id="coupon" maxlength="40" placeholder="{t(lang,"coupon_ph")}" style="text-transform:uppercase">
    <button type="button" class="btn btn2" id="couponBtn">{t(lang,"apply")}</button></div>
    <div id="couponMsg" style="margin-top:6px"></div>
    <label>{t(lang,"notes_opt")}</label><textarea name="notes" maxlength="500"></textarea>
    <label>{t(lang,"pay_method")} *</label>
    <label style="font-weight:400"><input type="radio" name="payment_method" value="cod" checked style="width:auto"> {pay_label("cod", lang)}</label>
    <label style="font-weight:400"><input type="radio" name="payment_method" value="vodafone" style="width:auto" {'disabled' if not vf else ''}> {pay_label("vodafone", lang)}{'' if vf else ' ('+t(lang,'unavailable_now')+')'}</label>
    <label style="font-weight:400"><input type="radio" name="payment_method" value="instapay" style="width:auto" {'disabled' if not ip else ''}> {pay_label("instapay", lang)}{'' if ip else ' ('+t(lang,'unavailable_now')+')'}</label>
    {vf_html}{ip_html}
    <div id="msg"></div><br><button class="btn" id="submitBtn">{t(lang,"confirm_order")}</button></form>
    <script>const L={json.dumps(L, ensure_ascii=False)};const CUR='{cur}',LOC='{loc}';</script>
    <script>
    function fmt(c){{let v=c/100;return (v%1?v.toFixed(2):v.toLocaleString(LOC))+' '+CUR}}
    let discount=0, appliedCoupon='';
    function summary(){{let c=getCart();let sub=c.reduce((s,i)=>s+i.price*i.qty,0);
      let sel=document.getElementById('gov');let fee=sel.selectedOptions[0]?.dataset.fee?+sel.selectedOptions[0].dataset.fee:0;
      document.getElementById('submitBtn').disabled=!c.length;
      document.getElementById('summary').innerHTML=c.length?c.map(i=>`${{escHtml(i.name)}} × ${{i.qty}} = ${{fmt(i.price*i.qty)}}`).join('<br>')+
      `<hr>${{L.subtotal}}: ${{fmt(sub)}}`+(discount?`<br>${{L.coupon_discount}} (${{appliedCoupon}}): −${{fmt(discount)}}`:'')+
      `<br>${{L.shipping}}: ${{fmt(fee)}}<h3>${{L.total}}: ${{fmt(sub-discount+fee)}}</h3>`:L.cart_empty+' <a href="/">'+L.back_store+'</a>'}}
    document.getElementById('gov').addEventListener('change',summary);
    document.getElementById('couponBtn').addEventListener('click',async()=>{{
      let code=document.getElementById('coupon').value.trim();
      let sub=getCart().reduce((s,i)=>s+i.price*i.qty,0);
      let msg=document.getElementById('couponMsg');
      if(!code){{discount=0;appliedCoupon='';msg.innerHTML='';summary();return}}
      let r=await fetch('/api/coupons/check',{{method:'POST',headers:{{'Content-Type':'application/json'}},
        body:JSON.stringify({{code:code,subtotal_cents:sub}})}});
      let j=await r.json().catch(()=>({{}}));
      if(r.ok){{discount=j.discount_cents;appliedCoupon=escHtml(j.code);
        msg.innerHTML='<span style="color:#166534;font-weight:700">'+L.coupon_applied+' '+fmt(discount)+'</span>';toast(L.coupon_applied)}}
      else{{discount=0;appliedCoupon='';msg.innerHTML='<span style="color:#991b1b;font-weight:700">'+escHtml(j.detail||L.coupon_bad)+'</span>'}}
      summary();}});
    document.querySelectorAll('input[name=payment_method]').forEach(r=>r.addEventListener('change',()=>{{
      let v=document.querySelector('input[name=payment_method]:checked').value;
      let a=document.getElementById('vfBox'),b=document.getElementById('ipBox');
      if(a)a.style.display=v==='vodafone'?'block':'none'; if(b)b.style.display=v==='instapay'?'block':'none';}}));
    refreshCart().then(summary);
    document.getElementById('f').addEventListener('submit',async e=>{{e.preventDefault();
      let btn=document.getElementById('submitBtn');btn.disabled=true;
      let data=Object.fromEntries(new FormData(e.target));data.items=getCart().map(i=>({{product_id:i.id,qty:i.qty}}));
      data.idempotency_key=sessionStorage.getItem('order_idem')||(crypto.randomUUID?crypto.randomUUID():String(Date.now())+Math.random());
      sessionStorage.setItem('order_idem',data.idempotency_key);
      let r=await fetch('/api/orders',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(data)}});
      let j=await r.json().catch(()=>({{}}));
      if(r.ok){{setCart([]);sessionStorage.removeItem('order_idem');location.href='/order-success?code='+encodeURIComponent(j.code)}}
      else{{document.getElementById('msg').innerHTML='<div class="err">'+escHtml(j.detail||L.problem)+'</div>';btn.disabled=false}}}});
    </script>"""
    return page(request, t(lang,"checkout"), body, store, user=user)

@app.get("/order-success")
def success(request: Request, code: str = ""):
    lang = lang_of(request)
    with closing(db()) as c: store = setting(c, "store_name")
    return page(request, t(lang,"order_done"), f'<div class="ok"><h1>{t(lang,"order_done")}</h1><p>{t(lang,"order_code")}: <b dir="ltr">{esc(code)}</b></p><p>{t(lang,"keep_code")}</p><a class="btn" href="/track">{t(lang,"track")}</a> <a class="btn btn2" href="/account">{t(lang,"account")}</a></div>', store, user=current_user(request))

@app.get("/track")
def track_page(request: Request):
    lang = lang_of(request)
    with closing(db()) as c: store = setting(c, "store_name")
    L = {k: t(lang, k) for k in ("status","coupon_discount","total","order_not_found","tl_new","tl_confirmed","tl_shipped","tl_delivered","tl_cancelled")}
    cur = "EGP" if lang == "en" else "ج.م"
    body = f"""<h1>{t(lang,'track_title')}</h1><form id="f" class="box">
    <label>{t(lang,'order_code')}</label><input name="code" required placeholder="ORD-...">
    <label>{t(lang,'mobile_plain')}</label><input name="phone" required inputmode="tel" placeholder="01xxxxxxxxx">
    <br><button class="btn">{t(lang,'track_btn')}</button><div id="msg" style="margin-top:12px"></div></form>
    <script>const L={json.dumps(L, ensure_ascii=False)};const CUR='{cur}';</script>""" + """
    <script>document.getElementById('f').addEventListener('submit',async e=>{e.preventDefault();
    let data=Object.fromEntries(new FormData(e.target));
    let r=await fetch('/api/track',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    let j=await r.json().catch(()=>({}));let m=document.getElementById('msg');
    if(r.ok){let steps=[['new',L.tl_new],['confirmed',L.tl_confirmed],['shipped',L.tl_shipped],['delivered',L.tl_delivered]];
      let idx=steps.findIndex(x=>x[0]===j.status);
      let tl=j.status==='cancelled'?'<div class="timeline"><div class="tl-step done"><span class="tl-dot">✕</span>'+L.tl_cancelled+'</div></div>'
        :'<div class="timeline">'+steps.map((x,i)=>'<div class="tl-step '+(i<=idx?'done':'')+'"><span class="tl-dot">'+(i<=idx?'✓':i+1)+'</span>'+x[1]+'</div>').join('')+'</div>';
      m.innerHTML='<div class="ok">'+L.status+': <b>'+j.status_label+'</b>'+tl+
      (j.discount_cents?L.coupon_discount+': −'+(j.discount_cents/100)+' '+CUR+'<br>':'')+
      L.total+': '+(j.total_cents/100)+' '+CUR+'<br>'+
      j.items.map(i=>escHtml(i.product_name)+' × '+i.qty).join('<br>')+'</div>'}
    else m.innerHTML='<div class="err">'+escHtml(j.detail||L.order_not_found)+'</div>';});</script>"""
    return page(request, t(lang,"track_title"), body, store, user=current_user(request))

def normalize_phone(raw):
    s = str(raw or "").strip()
    s = s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    s = re.sub(r"[\s\-()]", "", s)
    if s.startswith("+20"): s = "0" + s[3:]
    elif s.startswith("0020"): s = "0" + s[4:]
    elif s.startswith("20") and len(s) == 12: s = "0" + s[2:]
    return s if re.fullmatch(r"01[0125]\d{8}", s) else None


# ---------- تنبيهات تيليجرام ----------
def telegram_order_text(code, name, phone, gov, city, address, notes, payment, lines, subtotal, shipping, total, discount=0, coupon_code=''):
    items = "\n".join(f"• {n} × {q} = {money(price*q)}" for _, n, price, q in lines)
    text = (f"🛒 طلب جديد في Sakr Store\n"
            f"كود الطلب: {code}\n"
            f"العميل: {name}\nالموبايل: {phone}\n"
            f"العنوان: {gov} — {city} — {address}\n"
            f"المنتجات:\n{items}\n"
            f"المجموع: {money(subtotal)}" + (f" − خصم {money(discount)} ({coupon_code})" if discount else "") +
            f" + شحن {money(shipping)} = {money(total)}\n"
            f"الدفع: {PAYMENTS.get(payment, payment)}")
    if notes: text += f"\nملاحظات: {notes}"
    return text

def notify_telegram(text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id: return
    def _send():
        try:
            data = json.dumps({"chat_id": chat_id, "text": text}).encode()
            req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                         data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r: r.read()
        except Exception as e:  # التنبيه لا يعطّل الطلب أبدًا
            print(f"telegram notify failed: {type(e).__name__}", flush=True)
    threading.Thread(target=_send, daemon=True).start()

@app.post("/api/coupons/check")
async def coupon_check(request: Request):
    lang = lang_of(request)
    user = current_user(request)
    if not user:
        return JSONResponse({"detail": t(lang,"err_login_first_short")}, status_code=401)
    if rate_limited(f"coupon:{user['id']}:{client_ip(request)}", 20):
        return JSONResponse({"detail": t(lang,"err_attempts")}, status_code=429)
    try: data = await request.json()
    except Exception: return JSONResponse({"detail": t(lang,"err_bad_data")}, status_code=400)
    try: subtotal = max(0, min(int(data.get("subtotal_cents") or 0), 10**12))
    except Exception: subtotal = 0
    with closing(db()) as c:
        cp, discount, err = validate_coupon(c, data.get("code", ""), subtotal, lang)
    if err: return JSONResponse({"detail": err}, status_code=422)
    if not cp: return JSONResponse({"detail": t(lang,"err_coupon_write")}, status_code=422)
    return {"code": cp["code"], "discount_cents": discount}

@app.post("/api/cart/check")
async def cart_check(request: Request):
    """يحدّث السلة بالأسعار والمخزون الحاليين ويحذف غير المتاح."""
    lang = lang_of(request)
    try: data = await request.json()
    except Exception: return JSONResponse({"detail": t(lang,"err_bad_data")}, status_code=400)
    items_raw = data.get("items") or []
    if not isinstance(items_raw, list): return JSONResponse({"detail": t(lang,"err_cart_bad")}, status_code=422)
    wanted = {}
    for it in items_raw[:50]:
        try: pid, qty = int(it["product_id"]), int(it["qty"])
        except Exception: continue
        if qty > 0: wanted[pid] = wanted.get(pid, 0) + qty
    items = []
    with closing(db()) as c:
        for pid, qty in wanted.items():
            p = c.execute("SELECT * FROM products WHERE id=? AND published=1", (pid,)).fetchone()
            if not p or p["stock"] < 1: continue
            items.append({"id": pid, "name": p["name"], "price": p["price_cents"],
                          "stock": p["stock"], "qty": min(qty, p["stock"])})
    return {"items": items}

@app.post("/api/orders")
async def create_order(request: Request):
    lang = lang_of(request)
    user = current_user(request)
    if not user:
        return JSONResponse({"detail": t(lang,"err_login_first")}, status_code=401)
    if user["email"] and not user["email_verified"]:
        return JSONResponse({"detail": t(lang,"verify_first")}, status_code=403)
    try: data = await request.json()
    except Exception: return JSONResponse({"detail": t(lang,"err_bad_data")}, status_code=400)
    name = str(data.get("customer_name", "")).strip()
    phone = normalize_phone(data.get("phone", ""))
    gov = str(data.get("governorate", "")).strip()[:60]; city = str(data.get("city", "")).strip()[:100]
    address = str(data.get("address", "")).strip()[:300]; notes = str(data.get("notes", "")).strip()[:500]
    payment = str(data.get("payment_method", "cod")).strip()
    idem = re.sub(r"[^A-Za-z0-9-]", "", str(data.get("idempotency_key", "")))[:64]
    items_raw = data.get("items") or []
    if len(name) < 2 or len(name) > 100: return JSONResponse({"detail": t(lang,"err_name")}, status_code=422)
    if not phone: return JSONResponse({"detail": t(lang,"err_phone")}, status_code=422)
    if not gov or len(city) < 2 or len(address) < 5: return JSONResponse({"detail": t(lang,"err_address")}, status_code=422)
    if payment not in PAYMENTS: return JSONResponse({"detail": t(lang,"err_payment")}, status_code=422)
    with closing(db()) as c:
        if payment == "vodafone" and not setting(c, "vodafone_number"):
            return JSONResponse({"detail": t(lang,"err_vodafone_off")}, status_code=422)
        if payment == "instapay" and not setting(c, "instapay_number"):
            return JSONResponse({"detail": t(lang,"err_instapay_off")}, status_code=422)
    if not isinstance(items_raw, list) or not items_raw or len(items_raw) > 50:
        return JSONResponse({"detail": t(lang,"err_cart_empty")}, status_code=422)
    merged = {}
    for it in items_raw:
        if not isinstance(it, dict): return JSONResponse({"detail": t(lang,"err_cart_bad")}, status_code=422)
        pid, qty = it.get("product_id"), it.get("qty")
        if type(pid) is not int or type(qty) is not int:
            return JSONResponse({"detail": t(lang,"err_cart_bad")}, status_code=422)
        if qty < 1 or qty > 100: return JSONResponse({"detail": t(lang,"err_qty")}, status_code=422)
        merged[pid] = merged.get(pid, 0) + qty
        if merged[pid] > 100: return JSONResponse({"detail": t(lang,"err_qty")}, status_code=422)
    with closing(db()) as c:
        c.execute("BEGIN IMMEDIATE")
        try:
            if idem:
                prev = c.execute("SELECT code FROM orders WHERE user_id=? AND idempotency_key=?",
                                 (user["id"], idem)).fetchone()
                if prev:
                    c.rollback()
                    return JSONResponse({"code": prev["code"], "duplicate": True})
            g = c.execute("SELECT fee_cents FROM governorates WHERE name=? AND active=1", (gov,)).fetchone()
            if not g: c.rollback(); return JSONResponse({"detail": t(lang,"err_gov")}, status_code=422)
            subtotal, lines = 0, []
            for pid, qty in merged.items():
                p = c.execute("SELECT * FROM products WHERE id=? AND published=1", (pid,)).fetchone()
                if not p: c.rollback(); return JSONResponse({"detail": t(lang,"err_product_unavailable")}, status_code=422)
                cur = c.execute("UPDATE products SET stock=stock-? WHERE id=? AND stock>=?", (qty, pid, qty))
                if cur.rowcount != 1:
                    c.rollback(); return JSONResponse({"detail": t(lang,"err_stock", name=p["name"])}, status_code=409)
                subtotal += p["price_cents"] * qty
                lines.append((pid, p["name"], p["price_cents"], qty))
            shipping = g[0]
            coupon_code = str(data.get("coupon_code", "")).strip().upper()[:40]
            cp, discount, cerr = validate_coupon(c, coupon_code, subtotal, lang)
            if cerr: c.rollback(); return JSONResponse({"detail": cerr}, status_code=422)
            if cp:
                cur = c.execute("""UPDATE coupons SET used_count=used_count+1 WHERE id=? AND active=1
                    AND (max_uses=0 OR used_count<max_uses)""", (cp["id"],))
                if cur.rowcount != 1:
                    c.rollback(); return JSONResponse({"detail": t(lang,"err_coupon_used")}, status_code=409)
            else:
                discount, coupon_code = 0, ""
            coupon_id = cp["id"] if cp else None
            total = max(0, subtotal - discount) + shipping
            for _ in range(10):
                code = "ORD-" + datetime.now().strftime("%y%m%d") + "-" + secrets.token_hex(3).upper()
                try:
                    cur = c.execute("""INSERT INTO orders(code,customer_name,phone,governorate,city,address,notes,payment_method,
                        subtotal_cents,shipping_cents,total_cents,status,created_at,user_id,discount_cents,coupon_code,idempotency_key,coupon_id)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,'new',?,?,?,?,?,?)""",
                        (code, name, phone, gov, city, address, notes[:500], payment, subtotal, shipping, total,
                         datetime.now(timezone.utc).isoformat(), user["id"], discount, coupon_code, idem, coupon_id))
                    break
                except sqlite3.IntegrityError:
                    if idem:
                        prev = c.execute("SELECT code FROM orders WHERE user_id=? AND idempotency_key=?",
                                         (user["id"], idem)).fetchone()
                        if prev:
                            c.rollback()
                            return JSONResponse({"code": prev["code"], "duplicate": True})
                    continue
            else:
                c.rollback(); return JSONResponse({"detail": t(lang,"err_order_code")}, status_code=500)
            oid = cur.lastrowid
            c.executemany("INSERT INTO order_items(order_id,product_id,product_name,unit_price_cents,qty) VALUES(?,?,?,?,?)",
                          [(oid, *l) for l in lines])
            c.execute("UPDATE users SET governorate=?,city=?,address=? WHERE id=?",
                      (gov, city, address, user["id"]))
            c.commit()
        except Exception:
            c.rollback(); raise
    notify_telegram(telegram_order_text(code, name, phone, gov, city, address, notes[:500],
                                        payment, lines, subtotal, shipping, total, discount, coupon_code))
    email_order_to_customer(user, lang, code, name, gov, city, address, payment, lines,
                            subtotal, discount, coupon_code, shipping, total)
    return {"code": code, "subtotal_cents": subtotal, "discount_cents": discount, "coupon_code": coupon_code,
            "shipping_cents": shipping, "total_cents": total, "status": "new"}

@app.post("/api/track")
async def track(request: Request):
    lang = lang_of(request)
    try: data = await request.json()
    except Exception: return JSONResponse({"detail": t(lang,"err_bad_data")}, status_code=400)
    code = str(data.get("code", "")).strip().upper()[:40]; phone = normalize_phone(data.get("phone", ""))
    if not code or not phone: return JSONResponse({"detail": t(lang,"err_track_data")}, status_code=422)
    if rate_limited(f"track:{client_ip(request)}:{phone}", 20):
        return JSONResponse({"detail": t(lang,"err_attempts")}, status_code=429)
    with closing(db()) as c:
        o = c.execute("SELECT * FROM orders WHERE code=? AND phone=?", (code, phone)).fetchone()
        if not o: return JSONResponse({"detail": t(lang,"order_not_found")}, status_code=404)
        items = [dict(r) for r in c.execute("SELECT product_name,qty,unit_price_cents FROM order_items WHERE order_id=?", (o["id"],))]
    return {"code": o["code"], "status": o["status"], "status_label": status_label(o["status"], lang),
            "subtotal_cents": o["subtotal_cents"], "discount_cents": o["discount_cents"],
            "coupon_code": o["coupon_code"], "total_cents": o["total_cents"],
            "shipping_cents": o["shipping_cents"], "items": items}


# ---------- صفحات حساب العميل ----------
def _auth_page(request, title, body):
    with closing(db()) as c: store = setting(c, "store_name")
    resp = page(request, title, body, store, user=current_user(request))
    anon_csrf(request, resp)
    return resp

def _csrf_cookie(resp, token):
    resp.set_cookie("csrf_token", token, httponly=True, samesite="lax",
                    secure=os.environ.get("COOKIE_SECURE", "") == "1", max_age=60*60*12)
    return resp

@app.get("/register")
def register_page(request: Request, next: str = "/", error: str = ""):
    lang = lang_of(request)
    if current_user(request): return RedirectResponse(safe_next(next), status_code=303)
    token = request.cookies.get("csrf_token") or secrets.token_hex(16)
    msg = f'<div class="err">{esc(error)}</div>' if error else ""
    if not smtp_configured():
        msg += f'<div class="err">{t(lang,"email_not_active")}</div>'
    body = f"""<h1>{t(lang,'create_account')}</h1>{msg}
    <form method="post" action="/register" class="box">
    <input type="hidden" name="csrf" value="{token}"><input type="hidden" name="next" value="{esc(safe_next(next))}">
    <label>{t(lang,'full_name')} *</label><input name="name" required minlength="2" maxlength="100" autocomplete="name">
    <label>{t(lang,'mobile')} *</label><input name="phone" required inputmode="tel" placeholder="01xxxxxxxxx" autocomplete="tel">
    <label>{t(lang,'email')} *</label><input name="email" type="email" required maxlength="254" placeholder="name@example.com" autocomplete="email" dir="ltr">
    <label>{t(lang,'password_min')} *</label>{pw_field(lang, 'name="password" required minlength="8" autocomplete="new-password"')}
    <label>{t(lang,'password_confirm')} *</label>{pw_field(lang, 'name="password2" required minlength="8" autocomplete="new-password"')}
    <br><button class="btn">{t(lang,'create_account')}</button>
    <p class="muted">{t(lang,'have_account')} <a href="/login?next={quote(safe_next(next))}">{t(lang,'login')}</a></p></form>"""
    return _csrf_cookie(_auth_page(request, t(lang,"register"), body), token)

@app.post("/register")
def register(request: Request, csrf: str = Form(""), next: str = Form("/"), name: str = Form(...),
             phone: str = Form(...), email: str = Form(...),
             password: str = Form(...), password2: str = Form(...)):
    lang = lang_of(request)
    def fail(key):
        return RedirectResponse(f"/register?next={quote(safe_next(next))}&error={quote(t(lang,key))}", status_code=303)
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    if rate_limited(f"register:{client_ip(request)}", 20, 3600): return fail("err_attempts")
    name = name.strip()[:100]; phone_n = normalize_phone(phone); email_n = normalize_email(email)
    if len(name) < 2: return fail("err_name")
    if not phone_n: return fail("err_phone")
    if not email_n: return fail("err_email")
    if len(password) < 8 or len(password) > 128: return fail("err_password_len")
    if password != password2: return fail("err_password_match")
    with closing(db()) as c:
        existing = c.execute("SELECT * FROM users WHERE phone=? OR email=?", (phone_n, email_n)).fetchone()
        if existing:
            # حساب غير مؤكد بنفس البيانات: أكمل التأكيد بدل إنشاء مكرر
            if existing["phone"] == phone_n and existing["email"] == email_n and not existing["email_verified"]:
                uid = existing["id"]
            elif existing["phone"] == phone_n:
                return fail("err_phone_taken")
            else:
                return fail("err_email_taken")
        else:
            try:
                cur = c.execute("""INSERT INTO users(name,phone,email,email_verified,lang,password_hash,created_at)
                                   VALUES(?,?,?,0,?,?,?)""",
                                (name, phone_n, email_n, lang, hash_password(password),
                                 datetime.now(timezone.utc).isoformat()))
                c.commit(); uid = cur.lastrowid
            except sqlite3.IntegrityError:
                c.rollback(); return fail("err_email_taken")
    ok, err = create_and_send_code(uid, email_n, "verify", lang)
    warn = "" if ok else f"&error={quote(t(lang,err))}"
    return RedirectResponse(f"/verify-email?email={quote(email_n)}&next={quote(safe_next(next))}{warn}",
                            status_code=303)

@app.get("/verify-email")
def verify_email_page(request: Request, email: str = "", next: str = "/", error: str = "", msg: str = ""):
    lang = lang_of(request)
    token = request.cookies.get("csrf_token") or secrets.token_hex(16)
    note = (f'<div class="err">{esc(error)}</div>' if error else "") + \
           (f'<div class="ok">{esc(msg)}</div>' if msg else "")
    if not smtp_configured():
        note += f'<div class="err">{t(lang,"email_not_active")}</div>'
    body = f"""<h1>{t(lang,'verify_title')}</h1>{note}
    <form method="post" action="/verify-email" class="box">
    <input type="hidden" name="csrf" value="{token}"><input type="hidden" name="next" value="{esc(safe_next(next))}">
    <p>{t(lang,'verify_text')}</p>
    <label>{t(lang,'email')} *</label><input name="email" type="email" required value="{esc(email)}" dir="ltr" autocomplete="email">
    <label>{t(lang,'code')} *</label><input name="code" required inputmode="numeric" maxlength="6" pattern="[0-9]{{6}}" dir="ltr" autocomplete="one-time-code">
    <br><button class="btn">{t(lang,'verify_btn')}</button></form>
    <form method="post" action="/verify-email/resend" class="box">
    <input type="hidden" name="csrf" value="{token}"><input type="hidden" name="next" value="{esc(safe_next(next))}">
    <input type="hidden" name="email" value="{esc(email)}">
    <button class="btn btn2">{t(lang,'resend')}</button></form>"""
    return _csrf_cookie(_auth_page(request, t(lang,"verify_title"), body), token)

@app.post("/verify-email")
def verify_email(request: Request, csrf: str = Form(""), next: str = Form("/"),
                 email: str = Form(...), code: str = Form(...)):
    lang = lang_of(request)
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    email_n = normalize_email(email) or ""
    with closing(db()) as c:
        u = c.execute("SELECT * FROM users WHERE email=? OR pending_email=?",
                      (email_n, email_n)).fetchone() if email_n else None
    def fail(key):
        return RedirectResponse(f"/verify-email?email={quote(email_n)}&next={quote(safe_next(next))}&error={quote(t(lang,key))}",
                                status_code=303)
    if not u: return fail("err_code")
    ok, err = verify_email_code(u["id"], "verify", code)
    if not ok: return fail(err)
    with closing(db()) as c:
        try:
            if u["pending_email"] and u["pending_email"] == email_n:
                c.execute("UPDATE users SET email=?,pending_email='',email_verified=1,lang=? WHERE id=?",
                          (email_n, lang, u["id"]))
            else:
                c.execute("UPDATE users SET email_verified=1,lang=? WHERE id=?", (lang, u["id"]))
            c.commit()
        except sqlite3.IntegrityError:
            c.rollback(); return fail("err_email_taken")
    resp = RedirectResponse(safe_next(next), status_code=303)
    set_customer_cookie(resp, u["id"], u["session_version"] if "session_version" in u.keys() else 0)
    return resp

@app.post("/verify-email/resend")
def verify_email_resend(request: Request, csrf: str = Form(""), next: str = Form("/"),
                        email: str = Form("")):
    lang = lang_of(request)
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    email_n = normalize_email(email) or ""
    # رد موحّد: لا نكشف هل الإيميل مسجل أم لا
    if not smtp_configured():
        return RedirectResponse(f"/verify-email?email={quote(email_n)}&next={quote(safe_next(next))}&error={quote(t(lang,'email_not_active'))}",
                                status_code=303)
    with closing(db()) as c:
        u = c.execute("SELECT * FROM users WHERE email=? OR pending_email=?",
                      (email_n, email_n)).fetchone() if email_n else None
    if u and not (u["email"] == email_n and u["email_verified"]):
        create_and_send_code(u["id"], email_n, "verify", lang)
    return RedirectResponse(f"/verify-email?email={quote(email_n)}&next={quote(safe_next(next))}&msg={quote(t(lang,'resend_sent'))}",
                            status_code=303)

@app.get("/login")
def login_customer_page(request: Request, next: str = "/", error: str = ""):
    lang = lang_of(request)
    if current_user(request): return RedirectResponse(safe_next(next), status_code=303)
    token = request.cookies.get("csrf_token") or secrets.token_hex(16)
    msg = f'<div class="err">{esc(error)}</div>' if error else ""
    body = f"""<h1>{t(lang,'login')}</h1>{msg}
    <form method="post" action="/login" class="box">
    <input type="hidden" name="csrf" value="{token}"><input type="hidden" name="next" value="{esc(safe_next(next))}">
    <label>{t(lang,'login_id')} *</label><input name="identifier" required placeholder="name@example.com / 01xxxxxxxxx" autocomplete="username">
    <label>{t(lang,'password')} *</label>{pw_field(lang, 'name="password" required autocomplete="current-password"')}
    <br><button class="btn">{t(lang,'enter')}</button>
    <p class="muted"><a href="/forgot-password">{t(lang,'forgot')}</a></p>
    <p class="muted">{t(lang,'no_account')} <a href="/register?next={quote(safe_next(next))}">{t(lang,'register')}</a></p></form>"""
    return _csrf_cookie(_auth_page(request, t(lang,"login"), body), token)

@app.post("/login")
def login_customer(request: Request, csrf: str = Form(""), next: str = Form("/"),
                   identifier: str = Form(""), phone: str = Form(""), password: str = Form(...)):
    lang = lang_of(request)
    def fail(key):
        return RedirectResponse(f"/login?next={quote(safe_next(next))}&error={quote(t(lang,key))}", status_code=303)
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    ident = (identifier or phone).strip()
    email_n = normalize_email(ident)
    phone_n = normalize_phone(ident) if not email_n else None
    key = f"{request.client.host if request.client else '?'}:{(email_n or phone_n or ident).lower()}"
    now = time.time()
    attempts = [x for x in _customer_login_attempts.get(key, []) if now - x < 600]
    if len(attempts) >= 10: return fail("err_attempts")
    with closing(db()) as c:
        if email_n:
            u = c.execute("SELECT * FROM users WHERE email=?", (email_n,)).fetchone()
        elif phone_n:
            u = c.execute("SELECT * FROM users WHERE phone=?", (phone_n,)).fetchone()
        else:
            u = None
    if len(password) > 128:
        attempts.append(now); _customer_login_attempts[key] = attempts
        return fail("err_login")
    if not u:
        verify_password(password, "pbkdf2$" + "00" * 16 + "$" + "00" * 32)
    if not u or not verify_password(password, u["password_hash"]):
        attempts.append(now); _customer_login_attempts[key] = attempts
        return fail("err_login")
    _customer_login_attempts.pop(key, None)
    if u["email"] and not u["email_verified"]:
        create_and_send_code(u["id"], u["email"], "verify", lang)
        return RedirectResponse(f"/verify-email?email={quote(u['email'])}&next={quote(safe_next(next))}&error={quote(t(lang,'verify_first'))}",
                                status_code=303)
    with closing(db()) as c:
        c.execute("UPDATE users SET lang=? WHERE id=?", (lang, u["id"])); c.commit()
    resp = RedirectResponse(safe_next(next), status_code=303)
    set_customer_cookie(resp, u["id"], u["session_version"] if "session_version" in u.keys() else 0)
    return resp

@app.get("/forgot-password")
def forgot_page(request: Request, error: str = "", msg: str = ""):
    lang = lang_of(request)
    token = request.cookies.get("csrf_token") or secrets.token_hex(16)
    note = (f'<div class="err">{esc(error)}</div>' if error else "") + \
           (f'<div class="ok">{esc(msg)}</div>' if msg else "")
    if not smtp_configured():
        note += f'<div class="err">{t(lang,"email_not_active")}</div>'
    body = f"""<h1>{t(lang,'forgot_title')}</h1>{note}
    <form method="post" action="/forgot-password" class="box">
    <input type="hidden" name="csrf" value="{token}">
    <p>{t(lang,'forgot_text')}</p>
    <label>{t(lang,'email')} *</label><input name="email" type="email" required dir="ltr" autocomplete="email">
    <br><button class="btn">{t(lang,'send_code')}</button>
    <p class="muted"><a href="/login">{t(lang,'login')}</a></p></form>"""
    return _csrf_cookie(_auth_page(request, t(lang,"forgot_title"), body), token)

@app.post("/forgot-password")
def forgot_submit(request: Request, csrf: str = Form(""), email: str = Form(...)):
    lang = lang_of(request)
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    email_n = normalize_email(email) or ""
    if not smtp_configured():
        return RedirectResponse(f"/forgot-password?error={quote(t(lang,'email_not_active'))}", status_code=303)
    with closing(db()) as c:
        u = c.execute("SELECT * FROM users WHERE email=? AND email_verified=1",
                      (email_n,)).fetchone() if email_n else None
    if u:
        create_and_send_code(u["id"], email_n, "reset", lang)
    # رد موحّد دائمًا حتى لا يتسرب وجود الحساب
    return RedirectResponse(f"/reset-password?email={quote(email_n)}&msg={quote(t(lang,'forgot_sent'))}",
                            status_code=303)

@app.get("/reset-password")
def reset_page(request: Request, email: str = "", error: str = "", msg: str = ""):
    lang = lang_of(request)
    token = request.cookies.get("csrf_token") or secrets.token_hex(16)
    note = (f'<div class="err">{esc(error)}</div>' if error else "") + \
           (f'<div class="ok">{esc(msg)}</div>' if msg else "")
    body = f"""<h1>{t(lang,'reset_title')}</h1>{note}
    <form method="post" action="/reset-password" class="box">
    <input type="hidden" name="csrf" value="{token}">
    <label>{t(lang,'email')} *</label><input name="email" type="email" required value="{esc(email)}" dir="ltr" autocomplete="email">
    <label>{t(lang,'code')} *</label><input name="code" required inputmode="numeric" maxlength="6" pattern="[0-9]{{6}}" dir="ltr" autocomplete="one-time-code">
    <label>{t(lang,'new_password')} *</label>{pw_field(lang, 'name="password" required minlength="8" autocomplete="new-password"')}
    <label>{t(lang,'password_confirm')} *</label>{pw_field(lang, 'name="password2" required minlength="8" autocomplete="new-password"')}
    <br><button class="btn">{t(lang,'save_password')}</button></form>"""
    return _csrf_cookie(_auth_page(request, t(lang,"reset_title"), body), token)

@app.post("/reset-password")
def reset_submit(request: Request, csrf: str = Form(""), email: str = Form(...),
                 code: str = Form(...), password: str = Form(...), password2: str = Form(...)):
    lang = lang_of(request)
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    email_n = normalize_email(email) or ""
    def fail(key):
        return RedirectResponse(f"/reset-password?email={quote(email_n)}&error={quote(t(lang,key))}", status_code=303)
    if len(password) < 8 or len(password) > 128: return fail("err_password_len")
    if password != password2: return fail("err_password_match")
    with closing(db()) as c:
        u = c.execute("SELECT * FROM users WHERE email=? AND email_verified=1",
                      (email_n,)).fetchone() if email_n else None
    if not u: return fail("err_code")
    ok, err = verify_email_code(u["id"], "reset", code)
    if not ok: return fail(err)
    with closing(db()) as c:
        c.execute("UPDATE users SET password_hash=?,session_version=session_version+1 WHERE id=?", (hash_password(password), u["id"]))
        c.execute("DELETE FROM email_codes WHERE user_id=?", (u["id"],))
        c.commit()
    return RedirectResponse(f"/login?error={quote(t(lang,'msg_password_changed'))}", status_code=303)

@app.post("/logout")
def logout_customer(request: Request, csrf: str = Form("")):
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    resp = RedirectResponse("/", status_code=303)
    resp.delete_cookie("customer_session")
    return resp

@app.get("/account")
def account_page(request: Request, msg: str = ""):
    lang = lang_of(request)
    user = current_user(request)
    if not user: return RedirectResponse("/login?next=/account", status_code=303)
    token = request.cookies.get("csrf_token") or secrets.token_hex(16)
    with closing(db()) as c:
        store = setting(c, "store_name")
        orders = c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 100", (user["id"],)).fetchall()
    trs = "".join(f"""<tr><td><a href="/account/orders/{o['id']}">{esc(o['code'])}</a></td>
        <td>{esc(o['created_at'][:10])}</td><td>{money(o['total_cents'])}</td>
        <td>{esc(status_label(o['status'], lang))}</td>
        <td><button class="btn btn2" onclick="reorder({o['id']})">{t(lang,'reorder')}</button></td></tr>""" for o in orders)
    orders_html = (f'<div class="box"><table><tr><th>{t(lang,"order_code")}</th><th>{t(lang,"order_date")}</th><th>{t(lang,"total")}</th><th>{t(lang,"status")}</th><th></th></tr>{trs}</table></div>'
                   if orders else f'<div class="box">{t(lang,"no_orders")} <a href="/">{t(lang,"see_products")}</a></div>')
    orders_html += f"""<script>const REORDER_OK={json.dumps(t(lang,'toast_reorder'), ensure_ascii=False)};
    const REORDER_BAD={json.dumps(t(lang,'reorder_unavailable'), ensure_ascii=False)};</script>""" + """<script>
    async function reorder(oid){let r=await fetch('/api/account/orders/'+oid+'/reorder',{method:'POST'});
      let j=await r.json().catch(()=>({}));
      if(r.ok&&j.items&&j.items.length){let c=getCart();
        j.items.forEach(i=>{let f=c.find(x=>x.id===i.id);
          if(f){f.qty=Math.min(i.stock,f.qty+i.qty);f.price=i.price;f.name=i.name;f.stock=i.stock}
          else c.push(i)});
        setCart(c);toast(REORDER_OK);setTimeout(()=>location.href='/cart',700)}
      else toast(j.detail||REORDER_BAD)}
    </script>"""
    note = f'<div class="ok">{esc(msg)}</div>' if msg else ""
    gov_opts = "".join(f'<option value="{esc(g)}" {"selected" if user["governorate"]==g else ""}>{esc(gov_label(g, lang))}</option>' for g in GOVERNORATES)
    if user["email"] and user["email_verified"]:
        email_html = f"""<div class="box"><h2>{t(lang,'email_section')}</h2>
        <span dir="ltr">{esc(user['email'])}</span> — <b style="color:#166534">{t(lang,'email_verified')}</b>
        <form method="post" action="/account/email">
        <input type="hidden" name="csrf" value="{token}">
        <label>{t(lang,'change_email')}</label><input name="email" type="email" dir="ltr" placeholder="name@example.com">
        <br><button class="btn btn2">{t(lang,'save_email')}</button></form></div>"""
    else:
        pending = user["pending_email"] or user["email"] or ""
        email_html = f"""<div class="box"><h2>{t(lang,'email_section')}</h2>
        <p>{t(lang,'add_email')}</p>
        <form method="post" action="/account/email">
        <input type="hidden" name="csrf" value="{token}">
        <label>{t(lang,'email')}</label><input name="email" type="email" required dir="ltr" value="{esc(pending)}" placeholder="name@example.com">
        <br><button class="btn">{t(lang,'save_email')}</button></form></div>"""
    body = f"""<h1>{t(lang,'account')}</h1>{note}
    <div class="box">{t(lang,'name_label')}: <b>{esc(user['name'])}</b><br>{t(lang,'mobile_plain')}: <span dir="ltr">{esc(user['phone'])}</span></div>
    {email_html}
    <h2>{t(lang,'my_orders')}</h2>{orders_html}
    <form method="post" action="/account/address" class="box">
    <input type="hidden" name="csrf" value="{token}">
    <h2>{t(lang,'saved_address')}</h2>
    <label>{t(lang,'governorate')}</label><select name="governorate"><option value="">{t(lang,'choose_gov')}</option>{gov_opts}</select>
    <label>{t(lang,'city')}</label><input name="city" maxlength="100" value="{esc(user['city'])}">
    <label>{t(lang,'address')}</label><textarea name="address" maxlength="300">{esc(user['address'])}</textarea>
    <br><button class="btn">{t(lang,'save_address')}</button></form>
    <form method="post" action="/account/password" class="box">
    <input type="hidden" name="csrf" value="{token}">
    <h2>{t(lang,'change_password')}</h2>
    <label>{t(lang,'current_password')}</label>{pw_field(lang, 'name="current" required autocomplete="current-password"')}
    <label>{t(lang,'new_password')}</label>{pw_field(lang, 'name="new" required minlength="8" autocomplete="new-password"')}
    <br><button class="btn">{t(lang,'save_password')}</button></form>
    <form method="post" action="/logout"><input type="hidden" name="csrf" value="{token}">
    <button class="btn btn2">{t(lang,'logout')}</button></form>"""
    resp = page(request, t(lang,"account"), body, store, user=user)
    resp.set_cookie("csrf_token", token, httponly=True, samesite="lax",
                    secure=os.environ.get("COOKIE_SECURE", "") == "1", max_age=60*60*12)
    return resp

@app.get("/account/orders/{oid}")
def account_order_detail(request: Request, oid: int):
    lang = lang_of(request)
    user = current_user(request)
    if not user: return RedirectResponse("/login?next=/account", status_code=303)
    with closing(db()) as c:
        store = setting(c, "store_name")
        o = c.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (oid, user["id"])).fetchone()
        if not o: return HTMLResponse(t(lang,"not_found"), status_code=404)
        items = c.execute("SELECT * FROM order_items WHERE order_id=?", (oid,)).fetchall()
    rows = "".join(f"<tr><td>{esc(i['product_name'])}</td><td>{i['qty']}</td><td>{money(i['unit_price_cents'], lang)}</td><td>{money(i['unit_price_cents']*i['qty'], lang)}</td></tr>" for i in items)
    discount_html = f"{t(lang,'coupon_discount')} ({esc(o['coupon_code'])}): −{money(o['discount_cents'], lang)}<br>" if o['discount_cents'] else ""
    body = f"""<h1>{t(lang,'order')} {esc(o['code'])}</h1><div class="box">
    {status_timeline(o['status'], lang)}
    {t(lang,'status')}: <b>{esc(status_label(o['status'], lang))}</b><br>
    {t(lang,'address_label')}: {esc(gov_label(o['governorate'], lang))} — {esc(o['city'])} — {esc(o['address'])}<br>
    {t(lang,'payment_label')}: {esc(pay_label(o['payment_method'], lang))}<br>
    {t(lang,'subtotal')}: {money(o['subtotal_cents'], lang)}<br>{discount_html}{t(lang,'shipping')}: {money(o['shipping_cents'], lang)}<br>
    {t(lang,'total')}: <b>{money(o['total_cents'], lang)}</b>
    <table><tr><th>{t(lang,'product')}</th><th>{t(lang,'qty')}</th><th>{t(lang,'price')}</th><th>{t(lang,'total')}</th></tr>{rows}</table></div>
    <button class="btn" onclick="reorder({o['id']})">{t(lang,'reorder')}</button>
    <a class="btn btn2" href="/account">{t(lang,'back_account')}</a>
    <script>const REORDER_OK={json.dumps(t(lang,'toast_reorder'), ensure_ascii=False)};
    const REORDER_BAD={json.dumps(t(lang,'reorder_unavailable'), ensure_ascii=False)};</script>
    <script>
    async function reorder(oid){{let r=await fetch('/api/account/orders/'+oid+'/reorder',{{method:'POST'}});
      let j=await r.json().catch(()=>({{}}));
      if(r.ok&&j.items&&j.items.length){{let c=getCart();
        j.items.forEach(i=>{{let f=c.find(x=>x.id===i.id);
          if(f){{f.qty=Math.min(i.stock,f.qty+i.qty);f.price=i.price;f.name=i.name;f.stock=i.stock}}else c.push(i)}});
        setCart(c);toast(REORDER_OK);setTimeout(()=>location.href='/cart',700)}}
      else toast(j.detail||REORDER_BAD)}}
    </script>"""
    return page(request, t(lang,"order"), body, store, user=user)

@app.post("/account/email")
def account_email(request: Request, csrf: str = Form(""), email: str = Form(...)):
    lang = lang_of(request)
    user = current_user(request)
    if not user: return RedirectResponse("/login?next=/account", status_code=303)
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    email_n = normalize_email(email)
    if not email_n:
        return RedirectResponse(f"/account?msg={quote(t(lang,'err_email'))}", status_code=303)
    with closing(db()) as c:
        other = c.execute("SELECT id FROM users WHERE (email=? OR pending_email=?) AND id<>?",
                          (email_n, email_n, user["id"])).fetchone()
        if other:
            return RedirectResponse(f"/account?msg={quote(t(lang,'err_email_taken'))}", status_code=303)
        if user["email"] == email_n and user["email_verified"]:
            return RedirectResponse(f"/account?msg={quote(t(lang,'email_verified'))}", status_code=303)
        c.execute("UPDATE users SET pending_email=? WHERE id=?", (email_n, user["id"]))
        c.commit()
    ok, err = create_and_send_code(user["id"], email_n, "verify", lang)
    warn = "" if ok else f"&error={quote(t(lang,err))}"
    return RedirectResponse(f"/verify-email?email={quote(email_n)}&next=/account{warn}", status_code=303)

@app.post("/account/password")
def account_password(request: Request, csrf: str = Form(""), current: str = Form(...), new: str = Form(...)):
    from urllib.parse import quote as _q
    lang = lang_of(request)
    user = current_user(request)
    if not user: return RedirectResponse("/login?next=/account", status_code=303)
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    with closing(db()) as c:
        u = c.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
        if not verify_password(current, u["password_hash"]):
            return RedirectResponse(f"/account?msg={_q(t(lang,'err_current_password'))}", status_code=303)
        if len(new) < 8 or len(new) > 128:
            return RedirectResponse(f"/account?msg={_q(t(lang,'err_password_len'))}", status_code=303)
        c.execute("UPDATE users SET password_hash=?,session_version=session_version+1 WHERE id=?", (hash_password(new), user["id"]))
        c.commit()
        ver = c.execute("SELECT session_version FROM users WHERE id=?", (user["id"],)).fetchone()[0]
    resp = RedirectResponse(f"/account?msg={_q(t(lang,'msg_password_changed'))}", status_code=303)
    set_customer_cookie(resp, user["id"], ver)
    return resp

@app.post("/account/address")
def account_address(request: Request, csrf: str = Form(""), governorate: str = Form(""),
                    city: str = Form(""), address: str = Form("")):
    from urllib.parse import quote as _q
    lang = lang_of(request)
    user = current_user(request)
    if not user: return RedirectResponse("/login?next=/account", status_code=303)
    if not check_anon_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    governorate = governorate.strip() if governorate.strip() in GOVERNORATES else ""
    with closing(db()) as c:
        c.execute("UPDATE users SET governorate=?,city=?,address=? WHERE id=?",
                  (governorate, city.strip()[:100], address.strip()[:300], user["id"]))
        c.commit()
    return RedirectResponse(f"/account?msg={_q(t(lang,'msg_address_saved'))}", status_code=303)

@app.post("/api/account/orders/{oid}/reorder")
def reorder(request: Request, oid: int):
    lang = lang_of(request)
    user = current_user(request)
    if not user: return JSONResponse({"detail": t(lang,"err_login_first_short")}, status_code=401)
    with closing(db()) as c:
        o = c.execute("SELECT id FROM orders WHERE id=? AND user_id=?", (oid, user["id"])).fetchone()
        if not o: return JSONResponse({"detail": t(lang,"not_found")}, status_code=404)
        items = []
        for i in c.execute("SELECT product_id,qty FROM order_items WHERE order_id=?", (oid,)):
            if not i["product_id"]: continue
            p = c.execute("SELECT * FROM products WHERE id=? AND published=1", (i["product_id"],)).fetchone()
            if p and p["stock"] > 0:
                items.append({"id": p["id"], "name": p["name"], "price": p["price_cents"],
                              "stock": p["stock"], "qty": min(i["qty"], p["stock"])})
    if not items:
        return JSONResponse({"detail": t(lang,"reorder_unavailable")}, status_code=409)
    return {"items": items}

# ---------- لوحة التحكم ----------
def sign(msg): return hmac.new(SECRET_KEY.encode(), msg.encode(), hashlib.sha256).hexdigest()
def make_session():
    exp = str(int(time.time()) + 60 * 60 * 12)
    return f"{exp}.{sign('session:' + exp)}"
def valid_session(request):
    v = request.cookies.get("admin_session", "")
    if "." not in v: return False
    exp, sig = v.rsplit(".", 1)
    return exp.isdigit() and int(exp) > time.time() and hmac.compare_digest(sig, sign("session:" + exp))
def csrf_token(request): return sign("csrf:" + request.cookies.get("admin_session", ""))
def check_csrf(request, token):
    return valid_session(request) and hmac.compare_digest(str(token or ""), csrf_token(request))
def admin_guard(request):
    return None if valid_session(request) else RedirectResponse("/admin/login", status_code=303)

@app.get("/admin/login")
def login_page(error: str = ""):
    msg = '<div class="err">كلمة السر غير صحيحة</div>' if error else ""
    if not ADMIN_PASSWORD:
        msg += '<div class="err">لوحة التحكم معطلة: عيّن متغير البيئة ADMIN_PASSWORD أولًا (راجع README).</div>'
    return layout("دخول الإدارة", f"""<h1>دخول لوحة التحكم</h1>{msg}
    <form method="post" action="/admin/login" class="box"><label>كلمة السر</label>
    {pw_field('ar', 'name="password" required autocomplete="current-password"')}<br><button class="btn">دخول</button></form>""", "الإدارة", account=False)

@app.post("/admin/login")
def login(request: Request, password: str = Form(...)):
    ip = request.client.host if request.client else "?"
    now = time.time(); attempts = [t for t in _login_attempts.get(ip, []) if now - t < 600]
    if len(attempts) >= 10:
        return HTMLResponse("محاولات كثيرة، حاول بعد 10 دقائق", status_code=429)
    if not ADMIN_PASSWORD or len(password) > 256 or not hmac.compare_digest(password.encode(), ADMIN_PASSWORD.encode()):
        attempts.append(now); _login_attempts[ip] = attempts
        return RedirectResponse("/admin/login?error=1", status_code=303)
    _login_attempts.pop(ip, None)
    r = RedirectResponse("/admin", status_code=303)
    r.set_cookie("admin_session", make_session(), httponly=True, samesite="lax",
                 secure=os.environ.get("COOKIE_SECURE", "") == "1", max_age=60 * 60 * 12)
    return r

@app.post("/admin/logout")
def logout(request: Request, csrf: str = Form("")):
    if not check_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    r = RedirectResponse("/", status_code=303); r.delete_cookie("admin_session"); return r

def admin_layout(request, title, body):
    csrf = csrf_token(request)
    nav = f"""<div class="box"><a class="chip" href="/admin">الرئيسية</a><a class="chip" href="/admin/products">المنتجات</a>
    <a class="chip" href="/admin/orders">الطلبات</a><a class="chip" href="/admin/coupons">الكوبونات</a><a class="chip" href="/admin/customers">العملاء</a><a class="chip" href="/admin/settings">الإعدادات والشحن</a>
    <form method="post" action="/admin/logout" style="display:inline"><input type="hidden" name="csrf" value="{csrf}">
    <button class="chip">تسجيل خروج</button></form></div>"""
    return layout(title, nav + body, "لوحة التحكم", account=False)

@app.get("/admin")
def admin_home(request: Request):
    if (g := admin_guard(request)): return g
    cairo = ZoneInfo("Africa/Cairo")
    today_start = datetime.now(cairo).replace(hour=0, minute=0, second=0, microsecond=0)
    today_utc = today_start.astimezone(timezone.utc).isoformat()
    with closing(db()) as c:
        q = lambda sql, a=(): c.execute(sql, a).fetchone()[0]
        sales_today = q("SELECT COALESCE(SUM(total_cents),0) FROM orders WHERE status<>'cancelled' AND created_at>=?", (today_utc,))
        sales_total = q("SELECT COALESCE(SUM(total_cents),0) FROM orders WHERE status<>'cancelled'")
        orders_today = q("SELECT COUNT(*) FROM orders WHERE created_at>=?", (today_utc,))
        counts = {k: q("SELECT COUNT(*) FROM orders WHERE status=?", (k,)) for k in STATUSES}
        customers = q("SELECT COUNT(*) FROM users")
        top = c.execute("""SELECT oi.product_name, SUM(oi.qty) qty, SUM(oi.qty*oi.unit_price_cents) rev
            FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.status<>'cancelled'
            GROUP BY oi.product_name ORDER BY qty DESC LIMIT 5""").fetchall()
        low = c.execute("""SELECT name,stock FROM products WHERE published=1 AND stock<=3
                           ORDER BY stock ASC, id DESC""").fetchall()
    top_rows = "".join(f"<tr><td>{esc(t['product_name'])}</td><td>{t['qty']}</td><td>{money(t['rev'])}</td></tr>" for t in top) or '<tr><td colspan="3">لسه مفيش مبيعات</td></tr>'
    low_rows = "".join(f"<tr><td>{esc(t['name'])}</td><td>{t['stock']}</td></tr>" for t in low) or '<tr><td colspan="2">المخزون تمام ✓</td></tr>'
    status_chips = "".join(f'<a class="chip" href="/admin/orders?status={k}">{v}: {counts[k]}</a>' for k, v in STATUSES.items())
    body = f"""<h1>لوحة التحكم 📊</h1>
    <div class="stats">
    <div class="stat"><div class="num">{money(sales_today)}</div><div class="lbl">مبيعات النهارده (بدون الملغي)</div></div>
    <div class="stat"><div class="num">{money(sales_total)}</div><div class="lbl">إجمالي المبيعات (بدون الملغي)</div></div>
    <div class="stat"><div class="num">{orders_today}</div><div class="lbl">طلبات النهارده</div></div>
    <div class="stat"><div class="num">{customers}</div><div class="lbl">عميل مسجل</div></div>
    </div>
    <div class="box"><h3>الطلبات حسب الحالة</h3>{status_chips}
    <p><a class="btn btn2" href="/admin/orders/export.csv">⬇ تصدير الطلبات CSV</a></p></div>
    <div class="box"><h3>أفضل المنتجات مبيعًا</h3><table><tr><th>المنتج</th><th>الكمية المباعة</th><th>الإيراد</th></tr>{top_rows}</table></div>
    <div class="box"><h3>منتجات مخزونها قليل أو خلص</h3><table><tr><th>المنتج</th><th>المخزون</th></tr>{low_rows}</table></div>"""
    return admin_layout(request, "لوحة التحكم", body)

@app.get("/admin/coupons")
def admin_coupons(request: Request, msg: str = ""):
    if (g := admin_guard(request)): return g
    csrf = csrf_token(request)
    with closing(db()) as c:
        rows = c.execute("SELECT * FROM coupons ORDER BY id DESC").fetchall()
    trs = ""
    for cp in rows:
        val = f"{cp['value']}%" if cp["kind"] == "percent" else money(cp["value"])
        trs += f"""<tr><td><b dir="ltr">{esc(cp['code'])}</b></td><td>{val}</td>
        <td>{money(cp['min_subtotal_cents'])}</td><td>{esc(cp['expires_at'] or '—')}</td>
        <td>{cp['used_count']}{' / '+str(cp['max_uses']) if cp['max_uses'] else ''}</td>
        <td>{'مفعّل' if cp['active'] else 'موقوف'}</td>
        <td><form method="post" action="/admin/coupons/{cp['id']}/toggle" style="display:inline">
        <input type="hidden" name="csrf" value="{csrf}"><button>{'إيقاف' if cp['active'] else 'تفعيل'}</button></form>
        <form method="post" action="/admin/coupons/{cp['id']}/delete" style="display:inline" onsubmit="return confirm('حذف الكوبون؟')">
        <input type="hidden" name="csrf" value="{csrf}"><button>حذف</button></form></td></tr>"""
    note = f'<div class="ok">{esc(msg)}</div>' if msg else ""
    body = f"""<h1>كوبونات الخصم 🎟️</h1>{note}
    <form method="post" action="/admin/coupons" class="box"><input type="hidden" name="csrf" value="{csrf}">
    <h3>كوبون جديد</h3>
    <label>الكود *</label><input name="code" required maxlength="40" placeholder="مثال: SAKR10" style="text-transform:uppercase">
    <label>نوع الخصم</label><select name="kind"><option value="percent">نسبة مئوية %</option><option value="fixed">مبلغ ثابت بالجنيه</option></select>
    <label>قيمة الخصم *</label><input name="value" type="number" step="0.01" min="0" required>
    <label>حد أدنى لقيمة الطلب بالجنيه (0 = بدون حد)</label><input name="min_subtotal" type="number" step="0.01" min="0" value="0">
    <label>تاريخ الانتهاء (اختياري)</label><input name="expires_at" type="date">
    <label>حد الاستخدام (0 = بدون حد)</label><input name="max_uses" type="number" min="0" value="0">
    <br><button class="btn">إضافة الكوبون</button></form>
    <div class="box"><table><tr><th>الكود</th><th>الخصم</th><th>حد أدنى</th><th>ينتهي</th><th>الاستخدام</th><th>الحالة</th><th></th></tr>{trs or '<tr><td colspan="7">لسه مفيش كوبونات</td></tr>'}</table></div>"""
    return admin_layout(request, "الكوبونات", body)

@app.post("/admin/coupons")
def admin_coupon_create(request: Request, csrf: str = Form(""), code: str = Form(...), kind: str = Form("percent"),
                        value: float = Form(...), min_subtotal: float = Form(0),
                        expires_at: str = Form(""), max_uses: int = Form(0)):
    from urllib.parse import quote as _q
    if not check_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    code = re.sub(r"[^A-Z0-9_-]", "", code.strip().upper())[:40]
    if (not code or kind not in ("percent", "fixed") or not math.isfinite(value)
            or not math.isfinite(min_subtotal) or value <= 0 or min_subtotal < 0 or max_uses < 0):
        return RedirectResponse(f"/admin/coupons?msg={_q('بيانات الكوبون غير صالحة')}", status_code=303)
    if kind == "percent" and value > 100:
        return RedirectResponse(f"/admin/coupons?msg={_q('النسبة لا تتجاوز 100%')}", status_code=303)
    val = int(value) if kind == "percent" else int(round(value * 100))
    exp = expires_at.strip()
    if exp:
        try: datetime.strptime(exp, "%Y-%m-%d")
        except ValueError:
            return RedirectResponse(f"/admin/coupons?msg={_q('تاريخ الانتهاء غير صالح')}", status_code=303)
    with closing(db()) as c:
        if c.execute("SELECT 1 FROM coupons WHERE code=?", (code,)).fetchone():
            return RedirectResponse(f"/admin/coupons?msg={_q('الكود ده موجود قبل كده')}", status_code=303)
        c.execute("""INSERT INTO coupons(code,kind,value,min_subtotal_cents,expires_at,max_uses,active,created_at)
                     VALUES(?,?,?,?,?,?,1,?)""",
                  (code, kind, val, int(round(min_subtotal * 100)), exp, max_uses,
                   datetime.now(timezone.utc).isoformat()))
        c.commit()
    return RedirectResponse(f"/admin/coupons?msg={_q('اتضاف الكوبون بنجاح')}", status_code=303)

@app.post("/admin/coupons/{cid}/toggle")
def admin_coupon_toggle(request: Request, cid: int, csrf: str = Form("")):
    if not check_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    with closing(db()) as c:
        c.execute("UPDATE coupons SET active=1-active WHERE id=?", (cid,)); c.commit()
    return RedirectResponse("/admin/coupons", status_code=303)

@app.post("/admin/coupons/{cid}/delete")
def admin_coupon_delete(request: Request, cid: int, csrf: str = Form("")):
    if not check_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    with closing(db()) as c:
        c.execute("DELETE FROM coupons WHERE id=?", (cid,)); c.commit()
    return RedirectResponse("/admin/coupons", status_code=303)

@app.get("/admin/customers")
def admin_customers(request: Request):
    if (g := admin_guard(request)): return g
    with closing(db()) as c:
        rows = c.execute("""SELECT u.name,u.phone,u.created_at,
            COUNT(o.id) orders_count,
            COALESCE(SUM(CASE WHEN o.status<>'cancelled' THEN o.total_cents ELSE 0 END),0) spent
            FROM users u LEFT JOIN orders o ON o.user_id=u.id
            GROUP BY u.id ORDER BY spent DESC, u.id DESC""").fetchall()
    trs = "".join(f"""<tr><td>{esc(r['name'])}</td><td dir="ltr">{esc(r['phone'])}</td>
        <td>{r['orders_count']}</td><td>{money(r['spent'])}</td><td>{esc(r['created_at'][:10])}</td></tr>""" for r in rows)
    body = f"""<h1>العملاء 👥</h1><div class="box">
    <table><tr><th>الاسم</th><th>الموبايل</th><th>عدد الطلبات</th><th>إجمالي مشترياته</th><th>مسجل من</th></tr>
    {trs or '<tr><td colspan="5">لسه مفيش عملاء مسجلين</td></tr>'}</table></div>"""
    return admin_layout(request, "العملاء", body)

@app.get("/admin/orders/export.csv")
def admin_orders_csv(request: Request):
    if (g := admin_guard(request)): return g
    with closing(db()) as c:
        rows = c.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
        items = {}
        for i in c.execute("SELECT order_id,product_name,qty FROM order_items"):
            items.setdefault(i["order_id"], []).append(f"{i['product_name']} x{i['qty']}")
    def csv_safe(v):
        v = str(v)
        return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["code","created_at","customer","phone","governorate","city","address","items",
                "subtotal_egp","discount_egp","coupon","shipping_egp","total_egp","payment","status"])
    for o in rows:
        w.writerow([o["code"], o["created_at"], csv_safe(o["customer_name"]), o["phone"], o["governorate"],
                    csv_safe(o["city"]), csv_safe(o["address"]), csv_safe(" | ".join(items.get(o["id"], []))),
                    o["subtotal_cents"]/100, o["discount_cents"]/100, o["coupon_code"],
                    o["shipping_cents"]/100, o["total_cents"]/100,
                    PAYMENTS.get(o["payment_method"], o["payment_method"]),
                    STATUSES.get(o["status"], o["status"])])
    return PlainTextResponse("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": "attachment; filename=sakr-orders.csv"})

@app.get("/admin/products")
def admin_products(request: Request):
    if (g := admin_guard(request)): return g
    csrf = csrf_token(request)
    with closing(db()) as c:
        rows = c.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
        trs = ""
        for p in rows:
            trs += f"""<tr><td>{p['id']}</td><td>{esc(p['name'])}</td><td>{esc(p['category'])}</td><td>{money(p['price_cents'])}</td>
            <td>{p['stock']}</td><td>{'منشور' if p['published'] else 'مسودة/مخفي'}</td>
            <td><a href="/admin/products/{p['id']}/edit">تعديل</a>
            <form method="post" action="/admin/products/{p['id']}/toggle" style="display:inline"><input type="hidden" name="csrf" value="{csrf}">
            <button>{'إخفاء' if p['published'] else 'نشر'}</button></form>
            <form method="post" action="/admin/products/{p['id']}/delete" style="display:inline" onsubmit="return confirm('حذف المنتج نهائيًا؟')">
            <input type="hidden" name="csrf" value="{csrf}"><button>حذف</button></form></td></tr>"""
    return admin_layout(request, "المنتجات", f"""<h1>المنتجات</h1><a class="btn" href="/admin/products/new">+ منتج جديد</a>
    <div class="box"><table><tr><th>#</th><th>الاسم</th><th>التصنيف</th><th>السعر</th><th>المخزون</th><th>الحالة</th><th></th></tr>{trs}</table></div>""")

def product_form(request, p=None):
    csrf = csrf_token(request)
    action = f"/admin/products/{p['id']}/edit" if p else "/admin/products/new"
    imgs_html = ""
    if p:
        with closing(db()) as c: imgs = images_for(c, p["id"])
        imgs_html = '<div class="thumbs">' + "".join(f'<img src="/static/uploads/{esc(i)}">' for i in imgs) + "</div>"
    return admin_layout(request, "منتج", f"""<h1>{'تعديل منتج' if p else 'منتج جديد'}</h1>{imgs_html}
    <form method="post" action="{action}" enctype="multipart/form-data" class="box">
    <input type="hidden" name="csrf" value="{csrf}">
    <label>اسم المنتج *</label><input name="name" required maxlength="200" value="{esc(p['name']) if p else ''}">
    <label>الوصف</label><textarea name="description" maxlength="2000">{esc(p['description']) if p else ''}</textarea>
    <label>التصنيف</label><input name="category" maxlength="80" value="{esc(p['category']) if p else 'عام'}">
    <label>السعر بالجنيه *</label><input name="price" type="number" step="0.01" min="0" required value="{(p['price_cents']/100) if p else ''}">
    <label>المخزون *</label><input name="stock" type="number" min="0" required value="{p['stock'] if p else 0}">
    <label style="font-weight:400"><input type="checkbox" name="published" value="1" style="width:auto" {'checked' if p and p['published'] else ''}> منشور في المتجر</label>
    <label>صورة جديدة (JPG/PNG/WebP، حتى 5MB)</label><input type="file" name="image" accept="image/jpeg,image/png,image/webp">
    <br><button class="btn">حفظ</button></form>""")

@app.get("/admin/products/new")
def admin_product_new(request: Request):
    if (g := admin_guard(request)): return g
    return product_form(request)

@app.get("/admin/products/{pid}/edit")
def admin_product_edit(request: Request, pid: int):
    if (g := admin_guard(request)): return g
    with closing(db()) as c:
        p = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not p: return HTMLResponse("غير موجود", status_code=404)
    return product_form(request, p)

async def save_image(image):
    if image is None or not getattr(image, "filename", ""): return None
    data = await image.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE: raise ValueError("الصورة أكبر من 5MB")
    if data.startswith(b"\xff\xd8\xff"): ext = ".jpg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"): ext = ".png"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP": ext = ".webp"
    else: raise ValueError("نوع الصورة غير مدعوم (JPG/PNG/WebP فقط)")
    fn = secrets.token_hex(16) + ext
    (UPLOAD_DIR / fn).write_bytes(data)
    return fn

async def product_save(request, pid, csrf, name, description, category, price, stock, published, image):
    if not check_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    name = name.strip()[:200]; category = category.strip()[:80] or "عام"
    if (not name or not math.isfinite(price) or price < 0 or price > 10_000_000
            or stock < 0 or stock > 1_000_000):
        return HTMLResponse("بيانات غير صالحة", status_code=422)
    try: fn = await save_image(image)
    except ValueError as e: return HTMLResponse(esc(e), status_code=422)
    cents = int(round(price * 100))
    with closing(db()) as c:
        if pid is None:
            cur = c.execute("""INSERT INTO products(name,description,category,price_cents,stock,published,created_at)
                VALUES(?,?,?,?,?,?,?)""", (name, description.strip()[:2000], category, cents, stock, 1 if published else 0,
                datetime.now(timezone.utc).isoformat()))
            pid = cur.lastrowid
        else:
            c.execute("UPDATE products SET name=?,description=?,category=?,price_cents=?,stock=?,published=? WHERE id=?",
                      (name, description.strip()[:2000], category, cents, stock, 1 if published else 0, pid))
        if fn:
            # الصورة الجديدة تبقى الرئيسية وتظهر أولًا في المتجر
            c.execute("UPDATE product_images SET sort=sort+1 WHERE product_id=?", (pid,))
            c.execute("INSERT INTO product_images(product_id,filename,sort) VALUES(?,?,0)", (pid, fn))
        c.commit()
    return RedirectResponse("/admin/products", status_code=303)

@app.post("/admin/products/new")
async def admin_product_create(request: Request, csrf: str = Form(""), name: str = Form(...), description: str = Form(""),
        category: str = Form("عام"), price: float = Form(...), stock: int = Form(...),
        published: str = Form(""), image: UploadFile = File(None)):
    return await product_save(request, None, csrf, name, description, category, price, stock, published, image)

@app.post("/admin/products/{pid}/edit")
async def admin_product_update(request: Request, pid: int, csrf: str = Form(""), name: str = Form(...), description: str = Form(""),
        category: str = Form("عام"), price: float = Form(...), stock: int = Form(...),
        published: str = Form(""), image: UploadFile = File(None)):
    return await product_save(request, pid, csrf, name, description, category, price, stock, published, image)

@app.post("/admin/products/{pid}/toggle")
def admin_product_toggle(request: Request, pid: int, csrf: str = Form("")):
    if not check_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    with closing(db()) as c:
        c.execute("UPDATE products SET published=1-published WHERE id=?", (pid,)); c.commit()
    return RedirectResponse("/admin/products", status_code=303)

@app.post("/admin/products/{pid}/delete")
def admin_product_delete(request: Request, pid: int, csrf: str = Form("")):
    if not check_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    with closing(db()) as c:
        imgs = images_for(c, pid)
        c.execute("DELETE FROM products WHERE id=?", (pid,)); c.commit()
    for fn in imgs:
        if not fn.startswith("seed-"):
            (UPLOAD_DIR / Path(fn).name).unlink(missing_ok=True)
    return RedirectResponse("/admin/products", status_code=303)

@app.get("/admin/orders")
def admin_orders(request: Request, status: str = ""):
    if (g := admin_guard(request)): return g
    with closing(db()) as c:
        sql, args = "SELECT * FROM orders", []
        if status in STATUSES: sql += " WHERE status=?"; args.append(status)
        rows = c.execute(sql + " ORDER BY id DESC LIMIT 200", args).fetchall()
        trs = "".join(f"""<tr><td><a href="/admin/orders/{o['id']}">{esc(o['code'])}</a></td><td>{esc(o['customer_name'])}</td>
            <td dir="ltr">{esc(o['phone'])}</td><td>{esc(o['governorate'])}</td><td>{money(o['total_cents'])}</td>
            <td>{esc(PAYMENTS.get(o['payment_method'], o['payment_method']))}</td><td>{esc(STATUSES.get(o['status'], o['status']))}</td>
            <td>{esc(o['created_at'][:16].replace('T',' '))}</td></tr>""" for o in rows)
    chips = '<a class="chip" href="/admin/orders">الكل</a>' + "".join(
        f'<a class="chip" href="/admin/orders?status={k}">{v}</a>' for k, v in STATUSES.items())
    return admin_layout(request, "الطلبات", f"""<h1>الطلبات</h1>{chips}
    <div class="box"><table><tr><th>الكود</th><th>العميل</th><th>الموبايل</th><th>المحافظة</th><th>الإجمالي</th><th>الدفع</th><th>الحالة</th><th>التاريخ UTC</th></tr>{trs}</table></div>""")

@app.get("/admin/orders/{oid}")
def admin_order_detail(request: Request, oid: int):
    if (g := admin_guard(request)): return g
    csrf = csrf_token(request)
    with closing(db()) as c:
        o = c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if not o: return HTMLResponse("غير موجود", status_code=404)
        items = c.execute("SELECT * FROM order_items WHERE order_id=?", (oid,)).fetchall()
    rows = "".join(f"<tr><td>{esc(i['product_name'])}</td><td>{i['qty']}</td><td>{money(i['unit_price_cents'])}</td><td>{money(i['unit_price_cents']*i['qty'])}</td></tr>" for i in items)
    opts = "".join(f'<option value="{k}" {"selected" if o["status"]==k else ""}>{v}</option>' for k, v in STATUSES.items())
    return admin_layout(request, "طلب", f"""<h1>طلب {esc(o['code'])}</h1><div class="box">
    الاسم: {esc(o['customer_name'])}<br>الموبايل: <span dir="ltr">{esc(o['phone'])}</span><br>
    العنوان: {esc(o['governorate'])} — {esc(o['city'])} — {esc(o['address'])}<br>
    ملاحظات: {esc(o['notes'])}<br>الدفع: {esc(PAYMENTS.get(o['payment_method'], o['payment_method']))}<br>
    المجموع: {money(o['subtotal_cents'])}{f" − خصم {money(o['discount_cents'])} ({esc(o['coupon_code'])})" if o['discount_cents'] else ''} + شحن {money(o['shipping_cents'])} = <b>{money(o['total_cents'])}</b>
    <table><tr><th>المنتج</th><th>الكمية</th><th>السعر</th><th>الإجمالي</th></tr>{rows}</table></div>
    <form method="post" action="/admin/orders/{oid}/status" class="box"><input type="hidden" name="csrf" value="{csrf}">
    <label>حالة الطلب</label><select name="status">{opts}</select>
    <p class="muted">إلغاء الطلب يرجّع الكمية للمخزون مرة واحدة، والطلب الملغي لا يمكن تغيير حالته بعدها.</p>
    <button class="btn">حفظ الحالة</button></form>""")

@app.post("/admin/orders/{oid}/status")
def admin_order_status(request: Request, oid: int, csrf: str = Form(""), status: str = Form(...)):
    if not check_csrf(request, csrf): return HTMLResponse("CSRF", status_code=403)
    if status not in STATUSES: return HTMLResponse("حالة غير صالحة", status_code=422)
    with closing(db()) as c:
        c.execute("BEGIN IMMEDIATE")
        o = c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if not o: c.rollback(); return HTMLResponse("غير موجود", status_code=404)
        if o["status"] == "cancelled" and status != "cancelled":
            c.rollback(); return HTMLResponse("الطلب الملغي لا يمكن تغيير حالته", status_code=409)
        if status == "cancelled" and o["status"] != "cancelled" and not o["stock_restored"]:
            for i in c.execute("SELECT product_id,qty FROM order_items WHERE order_id=?", (oid,)):
                if i["product_id"]:
                    c.execute("UPDATE products SET stock=stock+? WHERE id=?", (i["qty"], i["product_id"]))
            if o["coupon_id"]:
                c.execute("UPDATE coupons SET used_count=MAX(used_count-1,0) WHERE id=?", (o["coupon_id"],))
            elif o["coupon_code"]:
                c.execute("UPDATE coupons SET used_count=MAX(used_count-1,0) WHERE code=?", (o["coupon_code"],))
            c.execute("UPDATE orders SET status='cancelled',stock_restored=1 WHERE id=?", (oid,))
        else:
            c.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))
        changed = o["status"] != status
        order_row = dict(o)
        items = c.execute("SELECT * FROM order_items WHERE order_id=?", (oid,)).fetchall()
        cust = (c.execute("SELECT * FROM users WHERE id=?", (o["user_id"],)).fetchone()
                if o["user_id"] else None)
        c.commit()
    if changed and cust:
        lines = [(i["product_id"], i["product_name"], i["unit_price_cents"], i["qty"]) for i in items]
        email_order_to_customer(cust, cust["lang"] or "ar", order_row["code"], order_row["customer_name"],
                                order_row["governorate"], order_row["city"], order_row["address"],
                                order_row["payment_method"], lines, order_row["subtotal_cents"],
                                order_row["discount_cents"], order_row["coupon_code"],
                                order_row["shipping_cents"], order_row["total_cents"], status=status)
    return RedirectResponse(f"/admin/orders/{oid}", status_code=303)

@app.get("/admin/settings")
async def admin_settings(request: Request):
    if (g := admin_guard(request)): return g
    csrf = csrf_token(request)
    with closing(db()) as c:
        s = {k: setting(c, k) for k in ["store_name", "vodafone_number", "instapay_number", "whatsapp_number"]}
        govs = c.execute("SELECT * FROM governorates ORDER BY name").fetchall()
    gov_rows = "".join(f"""<tr><td>{esc(g['name'])}</td>
        <td><input type="number" step="0.01" min="0" name="fee::{esc(g['name'])}" value="{g['fee_cents']/100}"></td>
        <td><input type="checkbox" name="active::{esc(g['name'])}" value="1" style="width:auto" {'checked' if g['active'] else ''}> توصيل متاح</td></tr>""" for g in govs)
    return admin_layout(request, "الإعدادات", f"""<h1>إعدادات المتجر</h1>
    <form method="post" action="/admin/settings" class="box"><input type="hidden" name="csrf" value="{csrf}">
    <label>اسم المتجر</label><input name="store_name" maxlength="100" value="{esc(s['store_name'])}">
    <label>رقم فودافون كاش (اتركه فارغًا إن لم يتوفر)</label><input name="vodafone_number" maxlength="30" value="{esc(s['vodafone_number'])}">
    <label>رقم/حساب إنستا باي (اتركه فارغًا إن لم يتوفر)</label><input name="instapay_number" maxlength="60" value="{esc(s['instapay_number'])}">
    <label>رقم واتساب (اختياري)</label><input name="whatsapp_number" maxlength="30" value="{esc(s['whatsapp_number'])}">
    <h2>رسوم الشحن حسب المحافظة</h2>
    <p class="muted">القيم الافتراضية الحالية (50 ج.م) مؤقتة وقابلة للتعديل — عدّلها لأسعار التوصيل الحقيقية قبل فتح المتجر.</p>
    <table><tr><th>المحافظة</th><th>رسوم الشحن بالجنيه</th><th></th></tr>{gov_rows}</table>
    <br><button class="btn">حفظ الإعدادات</button></form>""")

@app.post("/admin/settings")
async def admin_settings_save(request: Request):
    form = await request.form()
    if not check_csrf(request, form.get("csrf", "")): return HTMLResponse("CSRF", status_code=403)
    with closing(db()) as c:
        for k in ["store_name", "vodafone_number", "instapay_number", "whatsapp_number"]:
            v = str(form.get(k, "")).strip()[:100]
            if k == "store_name" and not v: v = "Sakr Store"
            c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, v))
        for g in GOVERNORATES:
            raw = form.get(f"fee::{g}")
            try:
                raw_f = float(raw)
                if not math.isfinite(raw_f): continue
                fee = max(0, min(int(round(raw_f * 100)), 10_000_000))
            except (TypeError, ValueError): continue
            active = 1 if form.get(f"active::{g}") else 0
            c.execute("UPDATE governorates SET fee_cents=?,active=? WHERE name=?", (fee, active, g))
        c.commit()
    return RedirectResponse("/admin/settings", status_code=303)


@app.get("/robots.txt")
def robots():
    return PlainTextResponse(f"User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /account\nDisallow: /checkout\nSitemap: {SITE_URL}/sitemap.xml\n")

@app.get("/sitemap.xml")
def sitemap():
    with closing(db()) as c:
        ids = [r[0] for r in c.execute("SELECT id FROM products WHERE published=1 ORDER BY id")]
    urls = ["/", "/wishlist", "/track"] + [f"/product/{i}" for i in ids]
    def entry(u):
        alt = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{SITE_URL}{u}?lang={l}"/>'
                      for l in ("ar", "en"))
        return f"<url><loc>{SITE_URL}{u}</loc>{alt}</url>"
    body = "".join(entry(u) for u in urls)
    return PlainTextResponse(f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        f'xmlns:xhtml="http://www.w3.org/1999/xhtml">{body}</urlset>',
        media_type="application/xml")

@app.get("/manifest.webmanifest")
def manifest():
    with closing(db()) as c: store = setting(c, "store_name")
    return JSONResponse({"name": store, "short_name": store, "start_url": "/", "display": "standalone",
                         "dir": "rtl", "lang": "ar", "background_color": "#0b1020", "theme_color": "#0b1020",
                         "icons": [{"src": "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><rect width='100' height='100' rx='22' fill='%230b1020'/><text x='50' y='70' font-size='56' text-anchor='middle' fill='%23d4af37' font-family='sans-serif' font-weight='bold'>S</text></svg>",
                                    "sizes": "any", "type": "image/svg+xml"}]})

@app.get("/healthz")
def healthz(): return {"ok": True}

@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "not found"}, status_code=exc.status_code)
    lang = lang_of(request)
    try:
        with closing(db()) as c: store = setting(c, "store_name")
    except Exception:
        store = "Sakr Store"
    if exc.status_code == 404:
        body = (f'<div class="box" style="text-align:center;padding:44px 20px">'
                f'<div style="font-size:56px" aria-hidden="true">🦅</div>'
                f'<h1>{t(lang,"page_not_found")}</h1><p class="muted">{t(lang,"page_not_found_text")}</p>'
                f'<a class="btn" href="/">{t(lang,"home")}</a></div>')
        resp = page(request, t(lang, "page_not_found"), body, store, user=current_user(request))
        resp.status_code = 404
        return resp
    return PlainTextResponse("Error", status_code=exc.status_code)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))


