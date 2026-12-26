"""اختبارات استغلال أمني على قاعدة اختبار فقط (نفس بيئة test_store)."""
import os, re, sqlite3, threading
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_store import client, store, order_payload, _insert_product, _csrf, _admin_client, _admin_csrf, SENT_EMAILS, _last_code
from fastapi.testclient import TestClient

DB = os.environ["DB_PATH"]

def _db(sql, args=()):
    with sqlite3.connect(DB) as c:
        r = c.execute(sql, args).fetchall(); c.commit(); return r

def _parallel_orders(payload_fn, n=8):
    cookie = client.cookies.get("customer_session")
    barrier = threading.Barrier(n); results = []
    def worker(i):
        c = TestClient(store.app)
        c.cookies.set("customer_session", cookie)
        barrier.wait()
        results.append(c.post("/api/orders", json=payload_fn(i)).status_code)
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    [t.start() for t in threads]; [t.join() for t in threads]
    return results

def _relogin_main():
    token = _csrf(client, "/login") if client.get("/account", follow_redirects=False).status_code != 200 else None
    if token:
        client.post("/login", data={"csrf": token, "next": "/account",
                    "identifier": "customer@test.example", "password": "test-pass-123"},
                    follow_redirects=False)

def test_coupon_and_stock_race_only_one_wins():
    pid = _insert_product("منتج سباق", 10000, 1)
    _db("""INSERT INTO coupons(code,kind,value,min_subtotal_cents,expires_at,max_uses,used_count,active,created_at)
           VALUES('RACE1','percent',50,0,'',1,0,1,'2026-01-01')""")
    def payload(i):
        p = order_payload(qty=1); p["items"] = [{"product_id": pid, "qty": 1}]
        p["coupon_code"] = " race1 "; p["idempotency_key"] = f"race-{i}"
        return p
    results = _parallel_orders(payload)
    assert results.count(200) == 1, results
    assert _db("SELECT stock FROM products WHERE id=?", (pid,))[0][0] == 0
    assert _db("SELECT used_count FROM coupons WHERE code='RACE1'")[0][0] == 1

def test_stock_race_never_oversells():
    pid = _insert_product("منتج سباق مخزون", 5000, 2)
    def payload(i):
        p = order_payload(qty=1); p["items"] = [{"product_id": pid, "qty": 1}]
        p["idempotency_key"] = f"stock-race-{i}"; return p
    results = _parallel_orders(payload)
    assert results.count(200) == 2, results
    assert _db("SELECT stock FROM products WHERE id=?", (pid,))[0][0] == 0

def test_idempotency_race_single_order():
    pid = _insert_product("منتج تكرار", 5000, 5)
    def payload(i):
        p = order_payload(qty=1); p["items"] = [{"product_id": pid, "qty": 1}]
        p["idempotency_key"] = "same-key-race"; return p
    results = _parallel_orders(payload)
    assert all(r == 200 for r in results), results
    assert _db("SELECT COUNT(*) FROM orders WHERE idempotency_key='same-key-race'")[0][0] == 1
    assert _db("SELECT stock FROM products WHERE id=?", (pid,))[0][0] == 4

def test_client_price_shipping_discount_tamper_ignored():
    pid = _insert_product("منتج تلاعب", 10000, 3)
    p = order_payload(qty=1); p["items"] = [{"product_id": pid, "qty": 1, "price": 1}]
    p.update({"subtotal_cents": 1, "shipping_cents": 0, "discount_cents": 99999, "total_cents": 1})
    r = client.post("/api/orders", json=p)
    assert r.status_code == 200 and r.json()["subtotal_cents"] == 10000
    assert r.json()["shipping_cents"] == 7000 and r.json()["discount_cents"] == 0

def test_bad_quantities_and_governorate_rejected():
    pid = _insert_product("منتج كميات", 1000, 500)
    for qty in (0, -1, 1.5, True, "2", 101):
        p = order_payload(qty=1); p["items"] = [{"product_id": pid, "qty": qty}]
        assert client.post("/api/orders", json=p).status_code == 422, qty
    p = order_payload(qty=1)
    p["items"] = [{"product_id": pid, "qty": 60}, {"product_id": pid, "qty": 60}]
    assert client.post("/api/orders", json=p).status_code == 422
    p = order_payload(qty=1); p["items"] = [{"product_id": pid, "qty": 1}]
    p["governorate"] = "محافظة وهمية"
    assert client.post("/api/orders", json=p).status_code == 422

def test_coupon_caps_and_states():
    pid = _insert_product("منتج كوبونات أمن", 10000, 10)
    _db("""INSERT INTO coupons(code,kind,value,min_subtotal_cents,expires_at,max_uses,used_count,active,created_at)
           VALUES('BIGFIXED','fixed',99999999,0,'',0,0,1,'2026-01-01'),
                  ('OFF','percent',10,0,'',0,0,0,'2026-01-01')""")
    p = order_payload(qty=1); p["items"] = [{"product_id": pid, "qty": 1}]; p["coupon_code"] = "BIGFIXED"
    r = client.post("/api/orders", json=p)
    assert r.status_code == 200 and r.json()["discount_cents"] == 10000
    assert r.json()["total_cents"] == 7000  # الشحن فقط، لا إجمالي سالب
    p["coupon_code"] = "OFF"
    assert client.post("/api/orders", json=p).status_code == 422

def test_cancel_twice_restores_once():
    pid = _insert_product("منتج إلغاء", 10000, 2)
    _db("""INSERT INTO coupons(code,kind,value,min_subtotal_cents,expires_at,max_uses,used_count,active,created_at)
           VALUES('CANCEL1','percent',10,0,'',1,0,1,'2026-01-01')""")
    p = order_payload(qty=1); p["items"] = [{"product_id": pid, "qty": 1}]; p["coupon_code"] = "CANCEL1"
    code = client.post("/api/orders", json=p).json()["code"]
    oid = _db("SELECT id FROM orders WHERE code=?", (code,))[0][0]
    a = _admin_client()
    for _ in range(2):
        a.post(f"/admin/orders/{oid}/status", data={"csrf": _admin_csrf(a), "status": "cancelled"},
               follow_redirects=False)
    assert _db("SELECT stock FROM products WHERE id=?", (pid,))[0][0] == 2
    assert _db("SELECT used_count FROM coupons WHERE code='CANCEL1'")[0][0] == 0
    # الملغي لا يرجع لحالة أخرى
    r = a.post(f"/admin/orders/{oid}/status", data={"csrf": _admin_csrf(a), "status": "new"},
               follow_redirects=False)
    assert r.status_code == 409

def test_otp_attempts_race_cannot_bypass_limit():
    c = TestClient(store.app)
    token = _csrf(c, "/register")
    r = c.post("/register", data={"csrf": token, "name": "عميل سباق", "phone": "01077777777",
               "email": "otp-race@test.example", "password": "otp-pass-123",
               "password2": "otp-pass-123"}, follow_redirects=False)
    assert "/verify-email" in r.headers["location"]
    code = _last_code("otp-race@test.example")
    uid = _db("SELECT id FROM users WHERE email='otp-race@test.example'")[0][0]
    wrong = "000000" if code != "000000" else "111111"
    barrier = threading.Barrier(10)
    def guess():
        barrier.wait(); store.verify_email_code(uid, "verify", wrong)
    ts = [threading.Thread(target=guess) for _ in range(10)]
    [t.start() for t in ts]; [t.join() for t in ts]
    attempts = _db("SELECT attempts FROM email_codes WHERE user_id=?", (uid,))[0][0]
    assert attempts <= 5, attempts
    ok, _ = store.verify_email_code(uid, "verify", code)
    assert not ok  # الكود الصحيح نفسه مقفل بعد استنفاد المحاولات

def test_password_reset_invalidates_old_session():
    c = TestClient(store.app)
    token = _csrf(c, "/login")
    r = c.post("/login", data={"csrf": token, "next": "/account",
               "identifier": "customer@test.example", "password": "test-pass-123"},
               follow_redirects=False)
    assert r.headers["location"] == "/account" and c.get("/account").status_code == 200
    old_cookie = c.cookies.get("customer_session")
    # استعادة كلمة السر من متصفح آخر
    c2 = TestClient(store.app)
    token = _csrf(c2, "/forgot-password")
    c2.post("/forgot-password", data={"csrf": token, "email": "customer@test.example"},
            follow_redirects=False)
    code = _last_code("customer@test.example")
    token = _csrf(c2, "/reset-password?email=customer@test.example")
    c2.post("/reset-password", data={"csrf": token, "email": "customer@test.example",
            "code": code, "password": "test-pass-123", "password2": "test-pass-123"},
            follow_redirects=False)
    c3 = TestClient(store.app); c3.cookies.set("customer_session", old_cookie)
    assert c3.get("/account", follow_redirects=False).status_code == 303

def test_idor_and_sql_injection_and_xss():
    oid = _db("SELECT id FROM orders ORDER BY id LIMIT 1")[0][0]
    guest = TestClient(store.app)
    assert guest.get(f"/account/orders/{oid}", follow_redirects=False).status_code == 303
    # مستخدم آخر لا يرى طلب غيره
    c = TestClient(store.app)
    token = _csrf(c, "/register")
    c.post("/register", data={"csrf": token, "name": "عميل آخر", "phone": "01066666666",
           "email": "other2@test.example", "password": "other-pass-123",
           "password2": "other-pass-123"}, follow_redirects=False)
    token = _csrf(c, "/verify-email?email=other2@test.example")
    c.post("/verify-email", data={"csrf": token, "next": "/account",
           "email": "other2@test.example", "code": _last_code("other2@test.example")},
           follow_redirects=False)
    assert c.get(f"/account/orders/{oid}").status_code == 404
    assert c.post(f"/api/account/orders/{oid}/reorder").status_code == 404
    # حقن SQL في الدخول والبحث
    token = _csrf(guest, "/login")
    r = guest.post("/login", data={"csrf": token, "identifier": "' OR 1=1 --",
                   "password": "x"}, follow_redirects=False)
    assert "error=" in r.headers["location"]
    assert guest.get("/?q=' OR 1=1 --").status_code == 200
    # XSS مخزن في اسم منتج يظهر مهربًا
    pid = _insert_product("<script>alert(1)</script>", 1000, 1)
    html = guest.get("/").text
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    assert "escHtml(j.detail" in guest.get("/checkout").text if guest.get("/checkout", follow_redirects=False).status_code == 200 else True

def test_csrf_origin_and_safe_next():
    r = client.post("/api/orders", json=order_payload(qty=1),
                    headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert store.safe_next("/\\evil.example") == "/"
    assert store.safe_next("//evil.example") == "/"
    assert store.safe_next("/account") == "/account"

def test_coupon_and_track_rate_limits():
    _relogin_main()
    store._rate_buckets.clear()
    codes = [client.post("/api/coupons/check",
             json={"code": f"GUESS{i}", "subtotal_cents": 10000}).status_code for i in range(25)]
    assert 429 in codes
    store._rate_buckets.clear()
    codes = [client.post("/api/track",
             json={"code": f"ORD-XXXXXX{i}", "phone": "01012345678"}).status_code for i in range(25)]
    assert 429 in codes
    store._rate_buckets.clear()

def test_upload_and_traversal_and_admin_unicode_password():
    a = _admin_client()
    csrf = _admin_csrf(a)
    r = a.post("/admin/products/new", data={"csrf": csrf, "name": "منتج صورة", "price": "10",
               "stock": "1"}, files={"image": ("x.svg", b"<svg onload=alert(1)>", "image/svg+xml")})
    assert r.status_code == 422
    assert client.get("/static/uploads/..%2f..%2fapp.py").status_code in (404, 422)
    assert client.get("/static/uploads/%2e%2e%2fstore.db").status_code in (404, 422)
    r = TestClient(store.app).post("/admin/login", data={"password": "كلمة-سر-عربية"},
                                   follow_redirects=False)
    assert r.status_code == 303  # لا 500

def test_csv_formula_injection_neutralized():
    _relogin_main()
    pid = _insert_product("منتج CSV", 1000, 2)
    p = order_payload(qty=1); p["items"] = [{"product_id": pid, "qty": 1}]
    p["customer_name"] = "=2+2+cmd|' /C calc'!A0"
    assert client.post("/api/orders", json=p).status_code == 200
    csv_text = _admin_client().get("/admin/orders/export.csv").text
    assert "'=2+2" in csv_text and "\n=2+2" not in csv_text

