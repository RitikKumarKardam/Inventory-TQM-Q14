"""Web application, role-based authentication, and TQM integration test suite."""

from web_app import app
from services.tqm_service import TQMService
from services.auth_service import AuthService

auth_service = AuthService()


def test_login_and_roles():
    client = app.test_client()

    # 1. Unauthenticated users are redirected to /login
    res = client.get("/")
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]

    # 2. Login page loads successfully (clean portal layout matching Image 2)
    res = client.get("/login")
    assert res.status_code == 200
    login_html = res.data.decode("utf-8")
    assert "Inventory Management Portal" in login_html
    assert "business_logo.png" in login_html
    assert "tab-admin" in login_html
    assert "tab-member" in login_html
    assert "btn-google-signin" in login_html
    # Sub-line explicitly absent
    assert "Enterprise Supply Chain" not in login_html
    # No icon before user ID or password labels
    assert "label-icon" not in login_html
    assert "bi-key" not in login_html

    # 3. Invalid credentials fail
    res = client.post("/login", data={"username": "wrong", "password": "bad", "role_hint": "Admin"}, follow_redirects=True)
    assert res.status_code == 200
    assert "Invalid User ID" in res.data.decode("utf-8")

    # Verify old 'admin' account credentials no longer exist
    res_old = client.post("/login", data={"username": "admin", "password": "admin123", "role_hint": "Admin"}, follow_redirects=True)
    assert "Invalid User ID" in res_old.data.decode("utf-8")

    # 4. Role Differentiation Test: Admin account blocked on Member login tab
    res_block_admin = client.post("/login", data={"username": "prariti", "password": "Rp@12345678", "role_hint": "Member"}, follow_redirects=True)
    assert res_block_admin.status_code == 200
    assert "Access Denied" in res_block_admin.data.decode("utf-8")
    assert "Administrator account" in res_block_admin.data.decode("utf-8")

    # 5. Role Differentiation Test: Member account blocked on Admin login tab
    res_block_member = client.post("/login", data={"username": "member", "password": "member123", "role_hint": "Admin"}, follow_redirects=True)
    assert res_block_member.status_code == 200
    assert "Access Denied" in res_block_member.data.decode("utf-8")
    assert "registered as a Member" in res_block_member.data.decode("utf-8")

    # 6. Member login succeeds on Member tab
    res = client.post("/login", data={"username": "member", "password": "member123", "role_hint": "Member"}, follow_redirects=True)
    assert res.status_code == 200
    assert "MEMBER" in res.data.decode("utf-8")
    assert "GMAIL" not in res.data.decode("utf-8")
    assert "GMAIL" not in res.data.decode("utf-8")

    # 7. Admin login succeeds on Admin tab with new credentials
    client.get("/logout")
    res = client.post("/login", data={"username": "prariti", "password": "Rp@12345678", "role_hint": "Admin"}, follow_redirects=True)
    assert res.status_code == 200
    assert "ADMIN" in res.data.decode("utf-8")
    assert "GMAIL" not in res.data.decode("utf-8")


def test_authenticated_web_routes():
    client = app.test_client()
    # Sign in as Admin
    client.post("/login", data={"username": "prariti", "password": "Rp@12345678"})

    routes = [
        "/",
        "/products",
        "/stock",
        "/suppliers",
        "/inspections",
        "/tqm",
        "/calculators",
        "/reports",
        "/viva-guide",
        "/profile",
        "/stakeholders",
        "/pos",
        "/procurement",
        "/warehouses",
        "/admin/members",
        "/api/metrics",
        "/api/pareto",
        "/api/abc",
        "/export/products",
        "/export/movements",
        "/export/fmea",
        "/export/audit",
    ]
    for r in routes:
        res = client.get(r)
        assert res.status_code == 200, f"Route {r} failed with status {res.status_code}"


def test_q14_navigation_compliance():
    tqm = TQMService("test_auditor")
    scorecard = tqm.get_navigation_audit_scorecard()
    assert scorecard["overall_score"] == "100%"
    assert len(scorecard["targets"]) == 5
    for target in scorecard["targets"]:
        assert "PASSED" in target["status"]


def test_abc_analysis_calculation():
    tqm = TQMService("test_auditor")
    abc = tqm.calculate_abc_analysis()
    assert abc["total_value"] > 0
    assert "A" in abc["summary"]
    assert "B" in abc["summary"]
    assert "C" in abc["summary"]
    assert len(abc["products"]) > 0


def test_eoq_calculation():
    result = TQMService.calculate_eoq(
        annual_demand=1200,
        ordering_cost=250,
        holding_cost_unit=15,
        lead_time_days=7,
        service_level_pct=95.0,
    )
    assert result["eoq"] == 200
    assert result["reorder_point"] > 0
    assert result["safety_stock"] > 0


def test_google_login():
    client = app.test_client()

    # 1. Google Auth Page Loads
    res = client.get("/login/google")
    assert res.status_code == 200
    assert "Sign in" in res.data.decode("utf-8")
    assert "Email or phone" in res.data.decode("utf-8")

    # 2. Login with student Ritik Kumar's Gmail
    res = client.post(
        "/login/google",
        data={"email": "ritikkumar2520301005@gmail.com", "full_name": "Ritik Kumar"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    body = res.data.decode("utf-8")
    assert "ritikkumar2520301005@gmail.com" in body
    assert "MEMBER" in body

    # 3. Login with Admin Gmail
    client.get("/logout")
    res = client.post(
        "/login/google",
        data={"email": "admin@amrapali.ac.in", "full_name": "Faculty Administrator"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    body = res.data.decode("utf-8")
    assert "admin@amrapali.ac.in" in body
    assert "ADMIN" in body

    # 4. Strict rejection: Deleted / Unregistered user (ritikkumarhempur5@gmail.com) is NOT allowed to sign in
    client.get("/logout")
    res = client.post(
        "/login/google",
        data={"email": "ritikkumarhempur5@gmail.com", "full_name": "Ritik Kumar"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    body = res.data.decode("utf-8")
    assert "No registered account found" in body

    # 5. Strict rejection: Stranger unregistered Gmail address is NOT allowed to sign in
    client.get("/logout")
    res = client.post(
        "/login/google",
        data={"email": "unregistered.stranger@gmail.com"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    body = res.data.decode("utf-8")
    assert "No registered account found" in body

    # 6. Direct Login: Sign in directly using registered Gmail as Username + Password
    client.get("/logout")
    res = client.post(
        "/login",
        data={"username": "ritikkumar2520301005@gmail.com", "password": "ritik123", "role_hint": "Member"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert "MEMBER" in res.data.decode("utf-8")
    assert "GMAIL" not in res.data.decode("utf-8")

    # 7. OAuth Callback route handles missing/cancelled authorization safely
    client.get("/logout")
    res = client.get("/login/google/callback?error=access_denied", follow_redirects=True)
    assert res.status_code == 200
    assert "cancelled or rejected" in res.data.decode("utf-8")


def test_captcha_security():
    client = app.test_client()

    # 1. /captcha.svg returns SVG image
    res = client.get("/captcha.svg")
    assert res.status_code == 200
    assert "image/svg+xml" in res.headers["Content-Type"]
    assert "<svg" in res.data.decode("utf-8")

    # 2. Invalid CAPTCHA is rejected
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC88"

    res = client.post(
        "/login",
        data={"username": "prariti", "password": "Rp@12345678", "captcha": "WRONG1", "role_hint": "Admin"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert "Invalid CAPTCHA code: Please enter the correct characters shown in the security box." in res.data.decode("utf-8")

    # 3. Valid CAPTCHA succeeds
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC88"

    res = client.post(
        "/login",
        data={"username": "prariti", "password": "Rp@12345678", "captcha": "SEC88", "role_hint": "Admin"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert "ADMIN" in res.data.decode("utf-8")


def test_user_profile_and_otp():
    app.config["TESTING"] = True
    client = app.test_client()

    # 1. Login as Member
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC99"
    client.post(
        "/login",
        data={"username": "member", "password": "member123", "captcha": "SEC99", "role_hint": "Member"},
        follow_redirects=True,
    )

    # 2. GET /profile as Member: Role section is READ-ONLY for members
    res = client.get("/profile")
    assert res.status_code == 200
    html = res.data.decode("utf-8")
    assert "User Profile &amp; Account Customization" in html
    assert "Full Name" in html
    assert "Mobile Number" in html
    assert "Age" in html
    assert "Role in This System" in html
    assert "Read-Only for Members" in html
    assert "System roles can only be decided and assigned by the" in html
    # Verify dark mode compatibility classes
    assert "profile-avatar-upload-box" in html
    assert "profile-mobile-banner" in html
    assert "profile-otp-box" in html

    # 3. Security Test: Member tries to escalate role to Admin -> SERVER REJECTS ROLE CHANGE
    res_post = client.post(
        "/profile",
        data={
            "full_name": "Ritik Kumar Kardam",
            "age": "22",
            "mobile_no": "+91 9999888877",
            "role": "Admin",  # Member attempts to self-assign Admin
        },
        follow_redirects=True,
    )
    assert res_post.status_code == 200
    assert "Profile information updated successfully!" in res_post.data.decode("utf-8")
    with client.session_transaction() as sess:
        # STRICTLY REMAINS MEMBER! Members cannot decide or change their own role.
        assert sess["user"]["role"] == "Member"
        assert sess["user"]["is_admin"] is False

    # 4. OTP Email Verification Flow: Request Genuine OTP
    res_otp_send = client.post(
        "/profile/send-otp",
        json={"email": "verified.ritik@amrapali.ac.in"},
    )
    assert res_otp_send.status_code == 200
    send_data = res_otp_send.get_json()
    assert send_data["success"] is True
    assert "otp" not in send_data  # Public JSON response contains NO spoof OTP!
    generated_otp = send_data["_test_otp"]  # Retrieved strictly from unit test harness

    # 5. Verify with WRONG OTP fails
    res_bad_verify = client.post(
        "/profile/verify-otp",
        json={"email": "verified.ritik@amrapali.ac.in", "otp": "000000"},
    )
    assert res_bad_verify.status_code == 400
    assert res_bad_verify.get_json()["success"] is False

    # 6. Verify with CORRECT OTP succeeds
    res_good_verify = client.post(
        "/profile/verify-otp",
        json={"email": "verified.ritik@amrapali.ac.in", "otp": generated_otp},
    )
    assert res_good_verify.status_code == 200
    good_data = res_good_verify.get_json()
    assert good_data["success"] is True
    assert "verified.ritik@amrapali.ac.in" in good_data["message"]

    # 7. Mobile Number Genuine OTP Verification Flow
    res_mob_send = client.post(
        "/profile/send-mobile-otp",
        json={"mobile_no": "9368039108"},
    )
    assert res_mob_send.status_code == 200
    mob_data = res_mob_send.get_json()
    assert mob_data["success"] is True
    assert "otp" not in mob_data  # Public response never exposes spoof OTP
    mob_otp = mob_data["_test_otp"]

    # Save SMS Gateway endpoint test
    res_gw = client.post(
        "/profile/save-sms-gateway",
        json={"provider": "fast2sms", "api_key": "test_fast2sms_api_key_12345"},
    )
    assert res_gw.status_code == 200
    assert res_gw.get_json()["success"] is True

    # Verify mobile with wrong OTP fails
    res_bad_mob = client.post(
        "/profile/verify-mobile-otp",
        json={"mobile_no": "9368039108", "otp": "000000"},
    )
    assert res_bad_mob.status_code == 400
    assert res_bad_mob.get_json()["success"] is False

    # Verify mobile with correct OTP succeeds
    res_good_mob = client.post(
        "/profile/verify-mobile-otp",
        json={"mobile_no": "9368039108", "otp": mob_otp},
    )
    assert res_good_mob.status_code == 200
    assert res_good_mob.get_json()["success"] is True
    assert "9368039108" in res_good_mob.get_json()["message"]

    # 8. Admin Authority Test: Admin user CAN decide and change role
    client.get("/logout")
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC88"
    client.post(
        "/login",
        data={"username": "prariti", "password": "Rp@12345678", "captcha": "SEC88", "role_hint": "Admin"},
        follow_redirects=True,
    )
    res_admin_profile = client.get("/profile")
    assert res_admin_profile.status_code == 200
    admin_html = res_admin_profile.data.decode("utf-8")
    assert "Admin Authority Active" in admin_html
    assert "profile-role-card" in admin_html


def test_admin_member_management():
    from database.db import get_conn
    conn = get_conn()
    conn.execute("DELETE FROM users WHERE username = 'testdummy'")
    conn.commit()
    conn.close()

    app.config["TESTING"] = True
    client = app.test_client()

    # 1. Non-admin (Member) cannot access /admin/members
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC01"
    client.post(
        "/login",
        data={"username": "member", "password": "member123", "captcha": "SEC01", "role_hint": "Member"},
        follow_redirects=True,
    )
    res_member = client.get("/admin/members", follow_redirects=True)
    assert "Access Denied" in res_member.data.decode("utf-8")

    # 2. Admin can access /admin/members
    client.get("/logout")
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC02"
    client.post(
        "/login",
        data={"username": "prariti", "password": "Rp@12345678", "captcha": "SEC02", "role_hint": "Admin"},
        follow_redirects=True,
    )
    res_admin = client.get("/admin/members")
    assert res_admin.status_code == 200
    html = res_admin.data.decode("utf-8")
    assert "Account Management" in html
    assert "Registered Accounts" in html
    assert "Total Accounts" in html
    # Strictly verified: "Return to Dashboard (Alt+D)" button removed from Account Management
    assert "Return to Dashboard (Alt+D)" not in html

    # 3. Create a test member account
    res_create = client.post(
        "/admin/members/create",
        json={
            "username": "testdummy",
            "password": "dummy123",
            "full_name": "Test Dummy User",
            "email": "dummy@amrapali.ac.in",
            "role": "Member",
            "mobile_no": "+91 9368039108",
            "age": 20,
        },
    )
    assert res_create.status_code == 200
    assert res_create.get_json()["success"] is True

    # Fetch user ID of testdummy
    users = auth_service.get_all_users()
    dummy_user = next((u for u in users if u["username"] == "testdummy"), None)
    assert dummy_user is not None
    dummy_id = dummy_user["id"]

    # 4. Role Management: Promote testdummy to Admin
    res_role_admin = client.post(
        "/admin/members/role",
        json={"user_id": dummy_id, "role": "Admin"},
    )
    assert res_role_admin.status_code == 200
    assert res_role_admin.get_json()["success"] is True
    u_after_role = next((u for u in auth_service.get_all_users() if u["id"] == dummy_id), None)
    assert u_after_role["role"] == "Admin"

    # Demote back to Member
    res_role_mem = client.post(
        "/admin/members/role",
        json={"user_id": dummy_id, "role": "Member"},
    )
    assert res_role_mem.status_code == 200
    assert res_role_mem.get_json()["success"] is True

    # 5. Suspend Account: Admin suspends testdummy
    res_susp = client.post(
        "/admin/members/status",
        json={"user_id": dummy_id, "status": "Suspended", "reason": "Academic audit review"},
    )
    assert res_susp.status_code == 200
    assert res_susp.get_json()["success"] is True

    # Verify suspended user cannot log in
    client.get("/logout")
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC03"
    res_login_susp = client.post(
        "/login",
        data={"username": "testdummy", "password": "dummy123", "captcha": "SEC03", "role_hint": "Member"},
        follow_redirects=True,
    )
    assert "temporarily suspended" in res_login_susp.data.decode("utf-8")

    # 6. Reactivate Account: Admin reactivates testdummy
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC04"
    client.post(
        "/login",
        data={"username": "prariti", "password": "Rp@12345678", "captcha": "SEC04", "role_hint": "Admin"},
        follow_redirects=True,
    )
    res_reactivate = client.post(
        "/admin/members/status",
        json={"user_id": dummy_id, "status": "Active"},
    )
    assert res_reactivate.status_code == 200

    # 7. Ban Account: Admin bans testdummy
    res_ban = client.post(
        "/admin/members/status",
        json={"user_id": dummy_id, "status": "Banned", "reason": "Violation policy"},
    )
    assert res_ban.status_code == 200

    # Verify banned user cannot log in
    client.get("/logout")
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC05"
    res_login_ban = client.post(
        "/login",
        data={"username": "testdummy", "password": "dummy123", "captcha": "SEC05", "role_hint": "Member"},
        follow_redirects=True,
    )
    assert "permanently banned" in res_login_ban.data.decode("utf-8")

    # 8. Delete Account: Admin deletes testdummy
    with client.session_transaction() as sess:
        sess["captcha"] = "SEC06"
    client.post(
        "/login",
        data={"username": "prariti", "password": "Rp@12345678", "captcha": "SEC06", "role_hint": "Admin"},
        follow_redirects=True,
    )
    res_del = client.post(
        "/admin/members/delete",
        json={"user_id": dummy_id},
    )
    assert res_del.status_code == 200
    assert res_del.get_json()["success"] is True

    # Verify testdummy is completely gone
    assert not any(u["username"] == "testdummy" for u in auth_service.get_all_users())

    # 9. Security Policy: Admin cannot delete self
    admin_id = next(u["id"] for u in auth_service.get_all_users() if u["username"] == "prariti")
    res_del_self = client.post("/admin/members/delete", json={"user_id": admin_id})
    assert res_del_self.status_code == 400
    assert "cannot delete your own" in res_del_self.get_json()["error"]

    # 10. Live Session Tracking & Audit Separation
    # Verify dashboard no longer contains ISO 9001 Quality Audit Trail
    res_dash = client.get("/")
    assert "ISO 9001 Quality Audit Trail" not in res_dash.data.decode("utf-8")
    assert "Recent Stock Movements" in res_dash.data.decode("utf-8")

    # Verify admin members page contains Live Session & Activity Tracking
    res_members = client.get("/admin/members")
    assert res_members.status_code == 200
    members_html = res_members.data.decode("utf-8")
    assert "Live Session" in members_html
    assert "Activity Tracking" in members_html
    assert "Active Now" in members_html
    assert "Member Live Session" not in members_html

    # Verify JSON endpoint /admin/members/live-sessions
    res_api = client.get("/admin/members/live-sessions")
    assert res_api.status_code == 200
    api_data = res_api.get_json()
    assert api_data["success"] is True
    assert "members" in api_data["data"]
    assert "logs" in api_data["data"]
    assert any(m["full_name"] == "Ritik Kumar" for m in api_data["data"]["members"])
    assert any(m["username"] == "prariti" and m["full_name"] == "Ritik Kardam" for m in api_data["data"]["members"])
    if api_data["data"]["logs"]:
        first_log = api_data["data"]["logs"][0]
        assert "created_at" in first_log
        assert len(first_log["created_at"]) == 19  # 'YYYY-MM-DD HH:MM:SS'

    # Verify dark-mode compatibility classes on Account Management page
    assert "member-primary-name" in members_html
    assert "badge-role-admin" in members_html
    assert "badge-role-member" in members_html
    assert "kpi-circle-blue" in members_html
    assert "modal-danger-callout" in members_html
    assert "modal-warning-callout" in members_html
    assert 'class="card-header" style="background: #f8fafc;' not in members_html


def test_logout_confirmation_and_all_devices():
    client1 = app.test_client()
    client2 = app.test_client()

    # 1. Both devices log in with prariti
    res1 = client1.post('/login', data={'username': 'prariti', 'password': 'Rp@12345678', 'role_hint': 'Admin'}, follow_redirects=True)
    assert res1.status_code == 200
    res2 = client2.post('/login', data={'username': 'prariti', 'password': 'Rp@12345678', 'role_hint': 'Admin'}, follow_redirects=True)
    assert res2.status_code == 200

    # 2. Both devices can access dashboard
    assert client1.get('/').status_code == 200
    assert client2.get('/').status_code == 200

    # 3. Check that the logout confirmation modal is present on the page
    dash_html = client1.get('/').data.decode('utf-8')
    assert 'modal-logout-confirm' in dash_html
    assert 'logout_all_devices' in dash_html
    assert 'Logout from all devices' in dash_html

    # 4. Device 1 logs out with all_devices=1
    res_logout = client1.post('/logout', data={'all_devices': '1'}, follow_redirects=True)
    assert res_logout.status_code == 200
    assert 'signed out from all devices' in res_logout.data.decode('utf-8')

    # 5. Device 1 is now logged out
    assert client1.get('/').status_code == 302

    # 6. Device 2 tries to access dashboard: it should be kicked out because of all_devices logout
    res2_kick = client2.get('/', follow_redirects=True)
    assert res2_kick.status_code == 200
    assert 'account was logged out from all devices' in res2_kick.data.decode('utf-8')


def test_sidebar_theme_toggle():
    client = app.test_client()
    res_login = client.post('/login', data={'username': 'prariti', 'password': 'Rp@12345678', 'role_hint': 'Admin'}, follow_redirects=True)
    assert res_login.status_code == 200

    dash = client.get('/')
    assert dash.status_code == 200
    html = dash.data.decode('utf-8')

    # Verify zero-flicker head script
    assert "localStorage.getItem('inventory_theme')" in html
    assert "data-theme" in html

    # Verify sidebar theme toggle elements
    assert 'sidebar-theme-wrap' in html
    assert 'sidebar-theme-toggle' in html
    assert 'theme-icon-orb' in html
    assert 'theme-switch-track' in html
    assert 'theme-mode-text' in html
    assert 'theme-switch-thumb' in html

    # Verify topbar toggle uses business logo on desktop, and three lines (bi-list) on mobile
    assert 'id="topbar-collapse-toggle"' in html
    assert 'topbar-logo-img' in html
    assert 'business_logo.png' in html
    assert 'id="mobile-menu-toggle"' in html
    assert 'bi-list' in html
    assert 'bi-layout-sidebar-inset' not in html
    # Verify sidebar brand title & subtitle
    assert '<span class="sidebar-brand-title">My Inventory</span>' in html
    assert '<span class="sidebar-brand-sub">Management System</span>' in html
    # Verify B.Tech-CSE removed from user card and admin is in user-card-name-row on same line
    assert '• B.Tech-CSE' not in html
    assert 'user-card-name-row' in html

    # Verify logout confirmation modal classes & bi-x-lg close icon
    assert 'modal-header-logout' in html
    assert 'logout-security-banner' in html
    assert 'logout-device-box' in html
    assert 'bi-x-lg' in html
    assert '#fffaf0' not in html

    # Verify CSS contains hover whiteout prevention rules
    with open('static/css/amrapali-theme.css') as f:
        css = f.read()
    assert '[data-theme="dark"] .table-amrapali tbody tr:hover' in css
    assert 'background-color: #192746 !important' in css
    assert '[data-theme="dark"] .modal-close' in css
    assert '[data-theme="dark"] .modal-header-logout' in css
    # Verify profile dark mode rules
    assert '[data-theme="dark"] .profile-role-card' in css
    assert '[data-theme="dark"] .profile-avatar-upload-box' in css
    assert '[data-theme="dark"] .profile-mobile-banner' in css
    assert '[data-theme="dark"] .profile-otp-box' in css


def test_product_delete_modal_and_stock_actions():
    client = app.test_client()
    client.post("/login", data={"username": "prariti", "password": "Rp@12345678", "role_hint": "Admin"}, follow_redirects=True)

    # 1. Products tab: verify custom delete modal UI & no browser confirm()
    res_prod = client.get("/products")
    assert res_prod.status_code == 200
    p_html = res_prod.data.decode("utf-8")
    assert "modal-delete-product" in p_html
    assert "modal-header-delete" in p_html
    assert "btn-delete-product" in p_html
    assert "onsubmit=\"return confirm" not in p_html

    # 2. Stock IN/OUT tab: verify Actions column, edit & delete movement modals
    res_stock = client.get("/stock")
    assert res_stock.status_code == 200
    s_html = res_stock.data.decode("utf-8")
    assert "<th>Actions</th>" in s_html
    assert "btn-edit-movement" in s_html
    assert "btn-delete-movement" in s_html
    assert "modal-edit-movement" in s_html
    assert "modal-delete-movement" in s_html

    # 3. Create a test product & test stock movements edit/delete
    from services.product_service import ProductService
    from services.inventory_service import InventoryService
    from models.product import ProductData
    from database.db import get_conn
    ps = ProductService(username="prariti")
    inv = InventoryService(username="prariti")

    test_sku = "ITM-9999"
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM products WHERE sku=?", (test_sku,))
    conn.commit()
    conn.close()

    ps.save_product(ProductData(
        sku=test_sku,
        name="Test Action Item",
        quantity=50,
        reorder_level=10,
        price=100.0,
        status="Active"
    ))

    conn = get_conn()
    prod = conn.execute("SELECT id, quantity FROM products WHERE sku=?", (test_sku,)).fetchone()
    conn.close()
    prod_id = prod["id"]
    assert prod["quantity"] == 50

    # Record an IN movement of 20 units
    inv.record_movement(prod_id, "IN", 20, "Batch #1 IN")
    conn = get_conn()
    p_after = conn.execute("SELECT quantity FROM products WHERE id=?", (prod_id,)).fetchone()
    mov = conn.execute("SELECT id, quantity FROM stock_movements WHERE product_id=? ORDER BY id DESC LIMIT 1", (prod_id,)).fetchone()
    conn.close()
    assert p_after["quantity"] == 70
    mov_id = mov["id"]

    # Test Edit Movement route: change from IN 20 to IN 30
    res_edit = client.post(
        f"/stock/movement/{mov_id}/edit",
        data={"product_id": prod_id, "movement_type": "IN", "quantity": 30, "note": "Updated Batch #1 IN"},
        follow_redirects=True
    )
    assert res_edit.status_code == 200
    conn = get_conn()
    p_edited = conn.execute("SELECT quantity FROM products WHERE id=?", (prod_id,)).fetchone()
    conn.close()
    assert p_edited["quantity"] == 80  # Base 50 + 30 = 80

    # Test Delete Movement route: delete movement
    res_del = client.post(f"/stock/movement/{mov_id}/delete", follow_redirects=True)
    assert res_del.status_code == 200
    conn = get_conn()
    p_deleted = conn.execute("SELECT quantity FROM products WHERE id=?", (prod_id,)).fetchone()
    cur_mov = conn.execute("SELECT id FROM stock_movements WHERE id=?", (mov_id,)).fetchone()
    conn.close()
    assert cur_mov is None
    assert p_deleted["quantity"] == 50  # Reverted back to initial 50!

    # Clean up
    ps.delete_product(prod_id)


def test_stakeholder_requirements_m01_to_m11():
    """Verify full M01-M11 Stakeholder Requirements, Poka-Yoke controls, RBAC, and End-to-End process flow."""
    from database.db import get_conn
    from services.pos_service import POSService
    from services.procurement_service import ProcurementService
    from services.warehouse_service import WarehouseService
    from services.stakeholder_service import StakeholderService

    client = app.test_client()
    client.post("/login", data={"username": "prariti", "password": "Rp@12345678"})

    # Verify Stakeholder Requirements option is NOT in the sidebar MAIN MENU
    res_dash = client.get("/")
    assert res_dash.status_code == 200
    assert "Stakeholders (M01-M11)" not in res_dash.data.decode("utf-8")

    # 1. Verify all 21 Stakeholder Requirement rows (FR-01 to FR-27, M01 to M11) appear on /stakeholders
    res_st = client.get("/stakeholders")
    assert res_st.status_code == 200
    st_html = res_st.data.decode("utf-8")
    for mod in [f"M{i:02d}" for i in range(1, 12)]:
        assert mod in st_html, f"Missing module {mod} on /stakeholders"
    assert "FR-01" in st_html
    assert "FR-21" in st_html
    assert "Super Software Admin" in st_html

    # 2. Verify M01-M11 functional pages render cleanly with real features
    res_pos = client.get("/pos")
    assert res_pos.status_code == 200
    pos_html = res_pos.data.decode("utf-8")
    assert "POS Billing Terminal" in pos_html
    assert "Promotions M07" in pos_html
    assert "Loyalty Customers M07" in pos_html

    res_proc = client.get("/procurement")
    assert res_proc.status_code == 200
    assert "Goods Receipt Notes (GRN)" in res_proc.data.decode("utf-8")

    res_wh = client.get("/warehouses")
    assert res_wh.status_code == 200
    assert "Multi-Store Warehouse" in res_wh.data.decode("utf-8")

    res_rep = client.get("/reports")
    assert res_rep.status_code == 200
    rep_html = res_rep.data.decode("utf-8")
    assert "Fast / Slow-Moving Product Analysis" in rep_html
    assert "Branch Performance Comparison" in rep_html

    res_tqm = client.get("/tqm")
    assert res_tqm.status_code == 200
    assert "Complaints &amp; CAPA (M10)" in res_tqm.data.decode("utf-8")

    res_adm = client.get("/admin/members")
    assert res_adm.status_code == 200
    adm_html = res_adm.data.decode("utf-8")
    assert "Staff Shift Rostering" in adm_html
    assert "Super Admin &amp; Multi-Business Platform Control" in adm_html

    # 3. Verify End-to-End Simulation API (/api/simulation/run)
    res_sim = client.post("/api/simulation/run")
    assert res_sim.status_code == 200
    sim_data = res_sim.get_json()
    assert sim_data["success"] is True
    assert sim_data["po_number"].startswith("PO-SIM-")
    assert sim_data["grn_number"].startswith("GRN-SIM-")
    assert sim_data["invoice_number"].startswith("INV-SIM-")

    # 4. Poka-Yoke Controls Verification
    # 4a. M02/M05: Prevent negative stock on POS checkout
    res_neg = client.post(
        "/pos/checkout",
        json={"items": [{"product_id": 1, "quantity": 999999}], "store_id": 1, "payment_method": "Cash"},
    )
    assert res_neg.status_code == 400
    assert "Poka-Yoke" in res_neg.get_json()["error"]

    # 4b. M02/M07: Coupon validation & POS checkout + Void Invoice restores stock
    conn = get_conn()
    qty_before = conn.execute("SELECT quantity FROM products WHERE id = 1").fetchone()["quantity"]
    conn.close()
    res_sale = client.post(
        "/pos/checkout",
        json={
            "items": [{"product_id": 1, "quantity": 1}],
            "customer_id": 1,
            "store_id": 1,
            "coupon_code": "WELCOME10",
            "payment_method": "UPI",
        },
    )
    assert res_sale.status_code == 200
    sale_json = res_sale.get_json()
    assert sale_json["success"] is True
    inv_no = sale_json["invoice_no"]

    res_void = client.post(f"/pos/invoice/{inv_no}/void", data={"reason": "Test void rollback"}, follow_redirects=True)
    assert res_void.status_code == 200
    conn = get_conn()
    qty_after_void = conn.execute("SELECT quantity FROM products WHERE id = 1").fetchone()["quantity"]
    conn.close()
    assert qty_after_void == qty_before

    # 4c. M04: Return without valid invoice blocked
    ret_bad = POSService.process_customer_return("INV-NONEXISTENT-999", 1, 1, "Defective")
    assert ret_bad["success"] is False

    # 4d. M05/M06: GRN Accepted + Rejected != Total Received blocked
    grn_bad = ProcurementService.record_grn(None, 1, 1, 1, "CH-001", "Tester", 10, 8, 1)
    assert grn_bad["success"] is False
    assert "Poka-Yoke" in grn_bad["error"]

    # 4e. M05: Same-store stock transfer blocked
    trf_bad = WarehouseService.create_stock_transfer(1, 1, 1, 2)
    assert trf_bad["success"] is False
    assert "Poka-Yoke" in trf_bad["error"]

    # 4f. M07: Duplicate phone customer registration blocked
    dup_cust = POSService.create_customer("Duplicate Phone User", "+91 9876500001")
    assert dup_cust["success"] is False
    assert "Poka-Yoke" in dup_cust["error"]

    # 4g. M10: CAPA closure without Root Cause / Corrective Action blocked
    comp_res = StakeholderService.create_complaint("Test Buyer", "9999988888", "Billing Discrepancy", "Test issue")
    assert comp_res["success"] is True
    conn = get_conn()
    comp_id = conn.execute("SELECT id FROM customer_complaints WHERE complaint_no = ?", (comp_res["complaint_no"],)).fetchone()["id"]
    conn.close()
    capa_bad = StakeholderService.update_complaint_capa(comp_id, "", "", "Resolved")
    assert capa_bad["success"] is False
    assert "Poka-Yoke" in capa_bad["error"]
    capa_ok = StakeholderService.update_complaint_capa(comp_id, "Tax rule typo", "Enabled auto-GST lock", "Resolved")
    assert capa_ok["success"] is True

    # 4h. M11: Duplicate business account blocked & Non-Admin RBAC blocked
    dup_biz = StakeholderService.create_platform_account("Amrapali University Logistics & Retail ERP", "Starter Retail", 5, 1, "2027-12-31")
    assert dup_biz["success"] is False
    assert "Poka-Yoke" in dup_biz["error"]

    # Validate coupon API + Admin backup download
    res_cp = client.post("/api/pos/validate-coupon", json={"coupon_code": "WELCOME10", "subtotal": 1000})
    assert res_cp.status_code == 200
    assert res_cp.get_json()["valid"] is True

    res_bk = client.get("/admin/backup/download")
    assert res_bk.status_code == 200

    client.get("/logout")
    client.post("/login", data={"username": "member", "password": "member123", "role_hint": "Member"})
    res_rb = client.post("/admin/platform/create", data={"business_name": "Unauthorized Biz"}, follow_redirects=True)
    assert "Access Denied" in res_rb.data.decode("utf-8")

    # Clean up temporary simulation/test records to keep database clean
    conn = get_conn()
    conn.execute("DELETE FROM purchase_orders WHERE po_number = ?", (sim_data["po_number"],))
    conn.execute("DELETE FROM goods_receipt_notes WHERE grn_number = ?", (sim_data["grn_number"],))
    conn.execute("DELETE FROM sales_invoices WHERE invoice_no IN (?, ?)", (sim_data["invoice_number"], inv_no))
    conn.execute("DELETE FROM customer_complaints WHERE id = ?", (comp_id,))
    conn.execute("UPDATE products SET quantity = quantity - 9 WHERE id = 1 AND quantity >= 9")
    conn.commit()
    conn.close()


if __name__ == '__main__':
    tests = [
        test_login_and_roles,
        test_authenticated_web_routes,
        test_q14_navigation_compliance,
        test_abc_analysis_calculation,
        test_eoq_calculation,
        test_google_login,
        test_captcha_security,
        test_user_profile_and_otp,
        test_admin_member_management,
        test_logout_confirmation_and_all_devices,
        test_sidebar_theme_toggle,
        test_product_delete_modal_and_stock_actions,
        test_stakeholder_requirements_m01_to_m11,
    ]
    passed = 0
    for t in tests:
        print(f"Running {t.__name__}...", end=" ", flush=True)
        t()
        print("PASSED")
        passed += 1
    print(f"\nALL {passed}/{len(tests)} TESTS PASSED SUCCESSFULLY!")







