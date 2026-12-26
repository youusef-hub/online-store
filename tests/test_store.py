import os, re, sqlite3, sys, tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["DB_PATH"] = str(Path(_tmp) / "test.db")
os.environ["ADMIN_PASSWORD"] = "test-admin-pass"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["SMTP_HOST"] = "smtp.test"
os.environ["SMTP_FROM"] = "orders@test.example"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
import app as store

client = TestClient(store.app)

SENT_EMAILS = []
def _fake_send_email(to, subject, text, html_body=""):
    SENT_EMAILS.append({"to": to, "subject": subject, "text": text, "html": html_body})
    return True
store.send_email = _fake_send_email

def _last_code(email):
    for m in reversed(SENT_EMAILS):
        if m["to"] == email:
            found = re.search(r"\b(\d{6})\b", m["text"])
            if found: return found.group(1)
    raise AssertionError(f"no code email for {email}: {SENT_EMAILS}")

def _csrf(c, path):
    return re.search(r'name="csrf" value="([^"]+)"', c.get(path).text).group(1)

def setup_module():
    with sqlite3.connect(os.environ["DB_PATH"]) as c:
        c.execute("UPDATE governorates SET fee_cents=7000 WHERE name='القاهرة'")
        cur = c.execute("""INSERT INTO products(name,description,category,price_cents,stock,published,created_at)
            VALUES('منتج اختبار','وصف','عام',20000,3,1,'2026-01-01')""")
        setup_module.pid = cur.lastrowid
        c.commit()
    # عميل مسجل ومؤكد الإيميل: الطلب بقى لازم يكون بحساب
    token = _csrf(client, "/register")
    r = client.post("/register", data={"csrf": token, "next": "/", "name": "عميل اختبار",
                    "phone": "01012345678", "email": "customer@test.example",
                    "password": "test-pass-123", "password2": "test-pass-123"},
                    follow_redirects=False)
    assert r.status_code == 303 and "/verify-email" in r.headers["location"], r.text
    # قبل التأكيد: لا دخول
    assert client.get("/account", follow_redirects=False).status_code == 303
    token = _csrf(client, "/verify-email?email=customer@test.example")
    r = client.post("/verify-email", data={"csrf": token, "next": "/account",
                    "email": "customer@test.example", "code": _last_code("customer@test.example")},
                    follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/account", r.text
    assert client.get("/account").status_code == 200

def order_payload(qty=2, phone="01012345678"):
    return {"customer_name": "عميل اختبار", "phone": phone, "governorate": "القاهرة",
            "city": "مدينة نصر", "address": "شارع الاختبار رقم 1", "notes": "",
            "payment_method": "cod", "items": [{"product_id": setup_module.pid, "qty": qty}]}

def stock():
    with sqlite3.connect(os.environ["DB_PATH"]) as c:
        return c.execute("SELECT stock FROM products WHERE id=?", (setup_module.pid,)).fetchone()[0]

def test_home_and_checkout_cod_default():
    r = client.get("/")
    assert r.status_code == 200 and "منتج اختبار" in r.text
    r = client.get("/checkout")
    assert 'value="cod" checked' in r.text  # الدفع عند الاستلام هو الافتراضي
    assert "الدفع عند الاستلام" in r.text

def test_draft_seed_not_public():
    r = client.get("/")
    assert "مسودة" not in r.text

def test_create_order_deducts_stock_and_shipping():
    before = stock()
    r = client.post("/api/orders", json=order_payload(qty=2))
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["subtotal_cents"] == 40000
    assert j["shipping_cents"] == 7000
    assert j["total_cents"] == 47000
    assert j["code"].startswith("ORD-")
    assert stock() == before - 2
    setup_module.code = j["code"]

def test_reject_qty_over_stock_without_deduction():
    before = stock()
    r = client.post("/api/orders", json=order_payload(qty=99))
    assert r.status_code == 409
    assert stock() == before

def test_invalid_phone_rejected():
    r = client.post("/api/orders", json=order_payload(qty=1, phone="12345"))
    assert r.status_code == 422

def test_track_order():
    r = client.post("/api/track", json={"code": setup_module.code, "phone": "01012345678"})
    assert r.status_code == 200 and r.json()["status"] == "new"
    r = client.post("/api/track", json={"code": setup_module.code, "phone": "01112345678"})
    assert r.status_code == 404

def test_admin_requires_login_and_csrf():
    anon = TestClient(store.app)
    r = anon.get("/admin", follow_redirects=False)
    assert r.status_code == 303 and "/admin/login" in r.headers["location"]
    r = anon.post("/admin/products/1/toggle", data={"csrf": "x"})
    assert r.status_code == 403
    # دخول صحيح
    r = anon.post("/admin/login", data={"password": "test-admin-pass"}, follow_redirects=False)
    assert r.status_code == 303
    assert anon.get("/admin").status_code == 200
    # بدون CSRF لا يمر تغيير الحالة
    r = anon.post("/admin/orders/1/status", data={"status": "confirmed", "csrf": "wrong"})
    assert r.status_code == 403

def test_cart_script_defined_before_page_scripts():
    # خطأ حقيقي حدث: سكربت السلة كان بعد محتوى الصفحة فصفحة السلة والطلب ظهرت فاضية
    for path in ("/cart", "/checkout"):
        html = client.get(path).text
        assert html.index("function getCart") < html.index("<main"), path
        assert "refreshCart" in html

def test_cart_check_refreshes_price_stock_and_drops_unavailable():
    r = client.post("/api/cart/check", json={"items": [
        {"product_id": setup_module.pid, "qty": 99},
        {"product_id": 99999, "qty": 1},
    ]})
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["price"] == 20000
    assert items[0]["qty"] == items[0]["stock"]  # الكمية مقصوصة على المخزون

def test_prepaid_payment_rejected_without_number():
    payload = order_payload(qty=1)
    payload["payment_method"] = "instapay"  # لا يوجد رقم إنستا باي في إعدادات الاختبار
    r = client.post("/api/orders", json=payload)
    assert r.status_code == 422

def test_guest_cannot_checkout_or_order():
    guest = TestClient(store.app)
    r = guest.get("/checkout", follow_redirects=False)
    assert r.status_code == 303 and "/login" in r.headers["location"]
    r = guest.post("/api/orders", json=order_payload(qty=1))
    assert r.status_code == 401
    home = guest.get("/").text
    assert "تسجيل الدخول" in home and "حساب جديد" in home

def test_account_shows_own_orders():
    r = client.get("/account")
    assert r.status_code == 200 and "طلباتي" in r.text and setup_module.code in r.text
    assert "حسابي" in client.get("/").text

def test_duplicate_phone_and_wrong_login_rejected():
    c2 = TestClient(store.app)
    token = re.search(r'name="csrf" value="([^"]+)"', c2.get("/register").text).group(1)
    r = c2.post("/register", data={"csrf": token, "name": "عميل تاني", "phone": "01012345678",
                "email": "other@test.example",
                "password": "test-pass-123", "password2": "test-pass-123"}, follow_redirects=False)
    assert r.status_code == 303 and "error=" in r.headers["location"]
    token = re.search(r'name="csrf" value="([^"]+)"', c2.get("/login").text).group(1)
    r = c2.post("/login", data={"csrf": token, "identifier": "01012345678", "password": "wrong-pass"},
                follow_redirects=False)
    assert r.status_code == 303 and "error=" in r.headers["location"]
    # الدخول الصحيح يشتغل
    token = re.search(r'name="csrf" value="([^"]+)"', c2.get("/login").text).group(1)
    r = c2.post("/login", data={"csrf": token, "next": "/account", "identifier": "customer@test.example",
                "password": "test-pass-123"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/account"
    assert c2.get("/account").status_code == 200

def test_telegram_order_text():
    text = store.telegram_order_text("ORD-TEST", "عميل", "01012345678", "القاهرة", "مدينة نصر",
        "شارع 1", "", "cod", [(1, "فينوم", 1000, 2)], 2000, 5000, 7000)
    assert "ORD-TEST" in text and "فينوم × 2" in text and "الدفع عند الاستلام" in text

def _insert_product(name, price, stock, cat="عام"):
    with sqlite3.connect(os.environ["DB_PATH"]) as c:
        cur = c.execute("""INSERT INTO products(name,description,category,price_cents,stock,published,created_at)
            VALUES(?, '', ?, ?, ?, 1, '2026-01-02')""", (name, cat, price, stock))
        c.commit(); return cur.lastrowid

def _admin_client():
    a = TestClient(store.app)
    r = a.post("/admin/login", data={"password": "test-admin-pass"}, follow_redirects=False)
    assert r.status_code == 303
    return a

def _admin_csrf(a):
    return re.search(r'name="csrf" value="([^"]+)"', a.get("/admin/coupons").text).group(1)

def test_sort_and_available_filter():
    _insert_product("منتج رخيص متاح", 500, 5)
    _insert_product("منتج غالي خلصان", 99900, 0)
    html = client.get("/?sort=price_asc").text.split('class="grid"',1)[1]
    assert html.index("منتج رخيص متاح") < html.index("منتج غالي خلصان")
    html = client.get("/?available=1").text.split('class="grid"',1)[1]
    assert "منتج رخيص متاح" in html and "منتج غالي خلصان" not in html
    assert "hero" in client.get("/").text and "المفضلة" in client.get("/").text

def test_coupon_apply_expired_min_and_cancel_returns_use():
    pid = _insert_product("منتج كوبون", 10000, 5)
    with sqlite3.connect(os.environ["DB_PATH"]) as c:
        c.execute("""INSERT INTO coupons(code,kind,value,min_subtotal_cents,expires_at,max_uses,used_count,active,created_at)
            VALUES('SAVE10','percent',10,5000,'',0,0,1,'2026-01-01')""")
        c.execute("""INSERT INTO coupons(code,kind,value,min_subtotal_cents,expires_at,max_uses,used_count,active,created_at)
            VALUES('OLD','percent',50,0,'2020-01-01',0,0,1,'2026-01-01')""")
        c.commit()
    r = client.post("/api/coupons/check", json={"code": "SAVE10", "subtotal_cents": 10000})
    assert r.status_code == 200 and r.json()["discount_cents"] == 1000
    assert client.post("/api/coupons/check", json={"code": "OLD", "subtotal_cents": 10000}).status_code == 422
    assert client.post("/api/coupons/check", json={"code": "SAVE10", "subtotal_cents": 1000}).status_code == 422
    payload = order_payload(qty=1); payload["items"] = [{"product_id": pid, "qty": 1}]
    payload["coupon_code"] = "save10"
    r = client.post("/api/orders", json=payload)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["discount_cents"] == 1000 and j["total_cents"] == 10000 - 1000 + 7000
    with sqlite3.connect(os.environ["DB_PATH"]) as c:
        assert c.execute("SELECT used_count FROM coupons WHERE code='SAVE10'").fetchone()[0] == 1
        oid = c.execute("SELECT id FROM orders WHERE code=?", (j["code"],)).fetchone()[0]
        stock_before = c.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()[0]
    setup_module.coupon_order_id = oid; setup_module.coupon_pid = pid
    a = _admin_client()
    r = a.post(f"/admin/orders/{oid}/status", data={"csrf": _admin_csrf(a), "status": "cancelled"},
               follow_redirects=False)
    assert r.status_code == 303
    with sqlite3.connect(os.environ["DB_PATH"]) as c:
        assert c.execute("SELECT used_count FROM coupons WHERE code='SAVE10'").fetchone()[0] == 0
        assert c.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()[0] == stock_before + 1

def test_saved_address_and_reorder():
    # العنوان اتحفظ من آخر طلب ويظهر في checkout وحسابي
    assert "مدينة نصر" in client.get("/checkout").text
    assert "عنوان التوصيل المحفوظ" in client.get("/account").text
    with sqlite3.connect(os.environ["DB_PATH"]) as c:
        oid = c.execute("SELECT id FROM orders WHERE code=?", (setup_module.code,)).fetchone()[0]
    r = client.post(f"/api/account/orders/{oid}/reorder")
    assert r.status_code == 200 and r.json()["items"], r.text
    assert "اطلب تاني" in client.get("/account").text
    assert "timeline" in client.get(f"/account/orders/{oid}").text

def test_admin_stats_customers_csv_and_seo():
    a = _admin_client()
    home = a.get("/admin").text
    assert "مبيعات النهارده" in home and "أفضل المنتجات" in home
    assert "01012345678" in a.get("/admin/customers").text
    assert "SAVE10" in a.get("/admin/coupons").text
    r = a.get("/admin/orders/export.csv")
    assert r.status_code == 200 and setup_module.code in r.text
    assert TestClient(store.app).get("/admin/orders/export.csv", follow_redirects=False).status_code == 303
    assert client.get("/wishlist").status_code == 200
    assert "/product/" in client.get("/sitemap.xml").text
    assert "Sitemap:" in client.get("/robots.txt").text
    assert client.get("/manifest.webmanifest").json()["name"]
    assert 'property="og:title"' in client.get("/").text

def test_language_toggle_rtl_ltr():
    c = TestClient(store.app)
    ar = c.get("/").text
    assert 'lang="ar" dir="rtl"' in ar and "تسجيل الدخول" in ar and "/lang/en" in ar
    r = c.get("/lang/en?next=/", follow_redirects=False)
    assert r.status_code == 303 and "lang=en" in r.headers.get("set-cookie", "")
    en = c.get("/").text
    assert 'lang="en" dir="ltr"' in en and "Sign in" in en and "Products" in en
    assert "Cash on delivery" in en and "/lang/ar" in en
    assert "Create a new account" in c.get("/register").text
    assert "Forgot your password" in c.get("/login").text
    assert "Shopping cart" in c.get("/cart").text
    # أسماء المنتجات تبقى كما هي
    assert "منتج اختبار" in en
    c.get("/lang/ar?next=/")
    assert 'lang="ar" dir="rtl"' in c.get("/").text

def _register_unverified(c, phone, email):
    token = _csrf(c, "/register")
    r = c.post("/register", data={"csrf": token, "name": "عميل كود", "phone": phone,
               "email": email, "password": "code-pass-123", "password2": "code-pass-123"},
               follow_redirects=False)
    assert r.status_code == 303 and "/verify-email" in r.headers["location"], r.text
    return _last_code(email)

def test_email_code_wrong_expired_and_attempts():
    c = TestClient(store.app)
    code = _register_unverified(c, "01098765432", "code@test.example")
    # كود غلط
    token = _csrf(c, "/verify-email?email=code@test.example")
    wrong = "000000" if code != "000000" else "111111"
    r = c.post("/verify-email", data={"csrf": token, "email": "code@test.example", "code": wrong},
               follow_redirects=False)
    assert "error=" in r.headers["location"]
    # انتهاء الصلاحية
    with sqlite3.connect(os.environ["DB_PATH"]) as db:
        db.execute("UPDATE email_codes SET expires_at='2020-01-01T00:00:00+00:00' "
                   "WHERE user_id=(SELECT id FROM users WHERE email='code@test.example')")
        db.execute("UPDATE email_codes SET created_at='2020-01-01T00:00:00+00:00' "
                   "WHERE user_id=(SELECT id FROM users WHERE email='code@test.example')")
        db.commit()
    token = _csrf(c, "/verify-email?email=code@test.example")
    r = c.post("/verify-email", data={"csrf": token, "email": "code@test.example", "code": code},
               follow_redirects=False)
    assert "error=" in r.headers["location"]
    # إعادة إرسال: كود جديد يبطل القديم
    token = _csrf(c, "/verify-email?email=code@test.example")
    r = c.post("/verify-email/resend", data={"csrf": token, "email": "code@test.example"},
               follow_redirects=False)
    assert r.status_code == 303
    new_code = _last_code("code@test.example")
    # 5 محاولات غلط تقفل الكود حتى لو الصح اتكتب بعدها
    for _ in range(5):
        token = _csrf(c, "/verify-email?email=code@test.example")
        bad = "000000" if new_code != "000000" else "111111"
        c.post("/verify-email", data={"csrf": token, "email": "code@test.example", "code": bad},
               follow_redirects=False)
    token = _csrf(c, "/verify-email?email=code@test.example")
    r = c.post("/verify-email", data={"csrf": token, "email": "code@test.example", "code": new_code},
               follow_redirects=False)
    assert "error=" in r.headers["location"]
    assert c.get("/account", follow_redirects=False).status_code == 303

def test_forgot_password_full_flow_and_uniform_response():
    c = TestClient(store.app)
    # رد موحّد لإيميل غير مسجل
    token = _csrf(c, "/forgot-password")
    r = c.post("/forgot-password", data={"csrf": token, "email": "nobody@test.example"},
               follow_redirects=False)
    assert r.status_code == 303 and "/reset-password" in r.headers["location"]
    assert not any(m["to"] == "nobody@test.example" for m in SENT_EMAILS)
    # إيميل مسجل ومؤكد
    token = _csrf(c, "/forgot-password")
    r = c.post("/forgot-password", data={"csrf": token, "email": "customer@test.example"},
               follow_redirects=False)
    assert "/reset-password" in r.headers["location"]
    code = _last_code("customer@test.example")
    token = _csrf(c, "/reset-password?email=customer@test.example")
    r = c.post("/reset-password", data={"csrf": token, "email": "customer@test.example",
               "code": code, "password": "new-pass-456", "password2": "new-pass-456"},
               follow_redirects=False)
    assert r.status_code == 303 and "/login" in r.headers["location"]
    # الدخول بكلمة السر الجديدة بالإيميل، والقديمة لا تعمل
    token = _csrf(c, "/login")
    r = c.post("/login", data={"csrf": token, "identifier": "customer@test.example",
               "password": "test-pass-123"}, follow_redirects=False)
    assert "error=" in r.headers["location"]
    token = _csrf(c, "/login")
    r = c.post("/login", data={"csrf": token, "next": "/account",
               "identifier": "01012345678", "password": "new-pass-456"}, follow_redirects=False)
    assert r.headers["location"] == "/account"
    # رجّع كلمة السر الأصلية لباقي الاختبارات
    with sqlite3.connect(os.environ["DB_PATH"]) as db:
        db.execute("UPDATE users SET password_hash=?,session_version=0 WHERE email='customer@test.example'",
                   (store.hash_password("test-pass-123"),))
        db.commit()

def test_order_email_sent_to_verified_customer():
    import time as _time
    pid = _insert_product("منتج إيميل", 3000, 2)
    before = len([m for m in SENT_EMAILS if m["to"] == "customer@test.example"])
    payload = order_payload(qty=1); payload["items"] = [{"product_id": pid, "qty": 1}]
    r = client.post("/api/orders", json=payload)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    for _ in range(50):
        mails = [m for m in SENT_EMAILS if m["to"] == "customer@test.example" and code in m["subject"]]
        if mails: break
        _time.sleep(0.1)
    assert mails, "order email not sent"
    assert "منتج إيميل" in mails[0]["text"] and code in mails[0]["text"]
    assert "<table" in mails[0]["html"]
    # تغيير الحالة من الأدمن يبعت إيميل تحديث
    with sqlite3.connect(os.environ["DB_PATH"]) as db:
        oid = db.execute("SELECT id FROM orders WHERE code=?", (code,)).fetchone()[0]
    a = _admin_client()
    a.post(f"/admin/orders/{oid}/status", data={"csrf": _admin_csrf(a), "status": "confirmed"},
           follow_redirects=False)
    for _ in range(50):
        upd = [m for m in SENT_EMAILS if m["to"] == "customer@test.example" and code in m["subject"]
               and "تم التأكيد" in m["subject"]]
        if upd: break
        _time.sleep(0.1)
    assert upd, "status email not sent"

def test_old_user_without_email_can_add_and_verify():
    # مستخدم قديم بالموبايل فقط (قبل الإيميل)
    with sqlite3.connect(os.environ["DB_PATH"]) as db:
        db.execute("""INSERT INTO users(name,phone,password_hash,created_at)
                      VALUES('عميل قديم','01055555555',?,'2026-01-01')""",
                   (store.hash_password("old-pass-123"),))
        db.commit()
    c = TestClient(store.app)
    token = _csrf(c, "/login")
    r = c.post("/login", data={"csrf": token, "next": "/account", "identifier": "01055555555",
               "password": "old-pass-123"}, follow_redirects=False)
    assert r.headers["location"] == "/account"
    assert "البريد الإلكتروني" in c.get("/account").text
    token = _csrf(c, "/account")
    r = c.post("/account/email", data={"csrf": token, "email": "old@test.example"},
               follow_redirects=False)
    assert "/verify-email" in r.headers["location"]
    token = _csrf(c, "/verify-email?email=old@test.example")
    r = c.post("/verify-email", data={"csrf": token, "next": "/account",
               "email": "old@test.example", "code": _last_code("old@test.example")},
               follow_redirects=False)
    assert r.headers["location"] == "/account"
    assert "الإيميل مؤكد" in c.get("/account").text

def test_smtp_not_configured_is_honest():
    old_host = os.environ.pop("SMTP_HOST", None)
    try:
        c = TestClient(store.app)
        assert "مش مفعّلة" in c.get("/register").text
        assert "مش مفعّلة" in c.get("/forgot-password").text
        assert store.smtp_configured() is False
        assert store.send_email.__wrapped__ if hasattr(store.send_email, "__wrapped__") else True
    finally:
        if old_host: os.environ["SMTP_HOST"] = old_host

def test_security_headers_and_gzip():
    r = client.get("/", headers={"Accept-Encoding": "gzip"})
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "camera=()" in r.headers["permissions-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert client.get("/account").headers.get("cache-control") == "no-store"

def test_canonical_hreflang_and_lang_query():
    r = client.get(f"/product/{setup_module.pid}")
    assert 'rel="canonical"' in r.text and 'hreflang="en"' in r.text and 'hreflang="ar"' in r.text
    en = client.get("/?lang=en")
    assert 'lang="en"' in en.text and 'dir="ltr"' in en.text
    ar = client.get("/?lang=ar")
    assert 'lang="ar"' in ar.text and 'dir="rtl"' in ar.text

def test_product_json_ld_real_data_no_ratings():
    r = client.get(f"/product/{setup_module.pid}")
    assert 'application/ld+json' in r.text and '"@type": "Product"' in r.text
    assert '"priceCurrency": "EGP"' in r.text and "aggregateRating" not in r.text
    home = client.get("/")
    assert '"@type": "OnlineStore"' in home.text

def test_bilingual_404_and_skip_link():
    r = client.get("/no-such-page-xyz")
    assert r.status_code == 404 and "الصفحة مش موجودة" in r.text
    r = client.get("/no-such-page-xyz?lang=en")
    assert r.status_code == 404 and "Page not found" in r.text
    assert 'class="skip-link"' in client.get("/").text
    assert client.get("/api/nope").status_code == 404

def test_sitemap_hreflang_alternates():
    r = client.get("/sitemap.xml")
    assert 'hreflang="ar"' in r.text and 'hreflang="en"' in r.text

def test_order_idempotency_no_double_charge():
    with sqlite3.connect(os.environ["DB_PATH"]) as c:
        c.execute("UPDATE products SET stock=5 WHERE id=?", (setup_module.pid,)); c.commit()
    payload = order_payload(qty=1); payload["idempotency_key"] = "test-idem-123"
    r1 = client.post("/api/orders", json=payload)
    assert r1.status_code == 200, r1.text
    r2 = client.post("/api/orders", json=payload)
    assert r2.status_code == 200 and r2.json()["code"] == r1.json()["code"]
    with sqlite3.connect(os.environ["DB_PATH"]) as c:
        stock = c.execute("SELECT stock FROM products WHERE id=?", (setup_module.pid,)).fetchone()[0]
        n = c.execute("SELECT COUNT(*) FROM orders WHERE idempotency_key='test-idem-123'").fetchone()[0]
    assert stock == 4 and n == 1

def test_header_guest_vs_logged_in_both_languages():
    guest = TestClient(store.app)
    ar = guest.get("/").text
    assert 'class="register-btn"' in ar and "حساب جديد" in ar and "تسجيل الدخول" in ar
    assert 'action="/logout"' not in ar
    guest.get("/lang/en?next=/")
    en = guest.get("/").text
    assert 'class="register-btn"' in en and "Create account" in en and "Sign in" in en
    # العميل المسجل (client من setup): لا حساب جديد ولا تسجيل دخول، بل حسابي وخروج
    ar_in = client.get("/").text
    assert 'class="register-btn"' not in ar_in and "حساب جديد" not in ar_in
    assert "حسابي" in ar_in and 'action="/logout"' in ar_in and "تسجيل الخروج" in ar_in
    client.get("/lang/en?next=/")
    en_in = client.get("/").text
    assert 'class="register-btn"' not in en_in and "Create account" not in en_in
    assert "My account" in en_in and 'action="/logout"' in en_in and "Sign out" in en_in
    client.get("/lang/ar?next=/")

def test_password_show_toggle_on_all_password_pages():
    guest = TestClient(store.app)
    for path, count in [("/register", 2), ("/login", 1), ("/reset-password", 2), ("/admin/login", 1)]:
        html = guest.get(path).text
        assert html.count('class="pw-toggle"') == count, path
        assert html.count('type="password"') == count, path  # مخفية افتراضيًا
        assert 'type="button" class="pw-toggle"' in html  # لا يرسل النموذج
        assert 'aria-label="إظهار كلمة السر"' in html, path
    account = client.get("/account").text  # تغيير كلمة السر: الحالية والجديدة
    assert account.count('class="pw-toggle"') == 2
    guest.get("/lang/en?next=/")
    assert 'aria-label="Show password"' in guest.get("/login").text
    assert 'aria-label="Show password"' in guest.get("/register").text

