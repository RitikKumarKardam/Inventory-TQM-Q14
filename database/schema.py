from database.db import get_conn, DB_PATH


def init_db() -> None:
    """Create the database schema without removing existing academic data."""
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'Admin',
            email TEXT UNIQUE,
            provider TEXT DEFAULT 'local',
            avatar_url TEXT
        );

        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT,
            email TEXT,
            address TEXT
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            category_id INTEGER,
            supplier_id INTEGER,
            quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
            reorder_level INTEGER NOT NULL DEFAULT 5 CHECK(reorder_level >= 0),
            price REAL NOT NULL DEFAULT 0 CHECK(price >= 0),
            status TEXT NOT NULL DEFAULT 'Active',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE SET NULL,
            FOREIGN KEY(supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS stock_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            movement_type TEXT NOT NULL CHECK(movement_type IN ('IN','OUT')),
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            note TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            action TEXT NOT NULL,
            entity TEXT,
            details TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS error_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            error_code TEXT NOT NULL,
            module TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku);
        CREATE INDEX IF NOT EXISTS idx_products_low_stock ON products(quantity, reorder_level);
        CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_log(created_at);
        CREATE INDEX IF NOT EXISTS idx_error_created_at ON error_log(created_at);

        CREATE TABLE IF NOT EXISTS inspection_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lot_number TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            supplier_id INTEGER,
            sample_size INTEGER NOT NULL DEFAULT 10,
            defects_found INTEGER NOT NULL DEFAULT 0,
            defect_type TEXT,
            inspection_status TEXT NOT NULL DEFAULT 'PASSED',
            inspector_name TEXT NOT NULL DEFAULT 'Ritik Kumar',
            remarks TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE,
            FOREIGN KEY(supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS fmea_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            failure_mode TEXT NOT NULL,
            cause TEXT NOT NULL,
            effect TEXT NOT NULL,
            severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 10),
            occurrence INTEGER NOT NULL CHECK(occurrence BETWEEN 1 AND 10),
            detection INTEGER NOT NULL CHECK(detection BETWEEN 1 AND 10),
            rpn INTEGER NOT NULL,
            recommended_action TEXT,
            action_taken TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS pdca_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phase TEXT NOT NULL CHECK(phase IN ('Plan', 'Do', 'Check', 'Act')),
            action TEXT NOT NULL,
            evidence TEXT,
            owner TEXT NOT NULL DEFAULT 'Ritik Kumar',
            status TEXT NOT NULL DEFAULT 'Complete',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS defect_log_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            defect_type TEXT NOT NULL,
            frequency INTEGER NOT NULL,
            cumulative_pct REAL NOT NULL,
            category TEXT DEFAULT 'Navigation',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS vendor_ratings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_id INTEGER NOT NULL,
            quality_score REAL NOT NULL DEFAULT 95.0,
            delivery_score REAL NOT NULL DEFAULT 90.0,
            compliance_score REAL NOT NULL DEFAULT 98.0,
            evaluation_notes TEXT,
            evaluated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(supplier_id) REFERENCES suppliers(id) ON DELETE CASCADE
        );

        /* =====================================================================
           TQM REVIEW & STAKEHOLDERS REQUIREMENTS SCHEMA (M01 to M11)
           ===================================================================== */
        CREATE TABLE IF NOT EXISTS stores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            location TEXT,
            is_active INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS brands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS store_inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(store_id) REFERENCES stores(id) ON DELETE CASCADE,
            FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE,
            UNIQUE(store_id, product_id)
        );

        CREATE TABLE IF NOT EXISTS stock_transfers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transfer_no TEXT UNIQUE NOT NULL,
            from_store_id INTEGER NOT NULL,
            to_store_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending', 'Approved', 'Dispatched', 'Received', 'Cancelled')),
            requested_by TEXT NOT NULL DEFAULT 'Storekeeper',
            approved_by TEXT,
            notes TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(from_store_id) REFERENCES stores(id),
            FOREIGN KEY(to_store_id) REFERENCES stores(id),
            FOREIGN KEY(product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS physical_stock_counts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_no TEXT UNIQUE NOT NULL,
            store_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            system_quantity INTEGER NOT NULL,
            physical_quantity INTEGER NOT NULL CHECK(physical_quantity >= 0),
            variance INTEGER NOT NULL,
            reason TEXT,
            auditor TEXT NOT NULL DEFAULT 'Quality Auditor',
            status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending', 'Approved', 'Adjusted')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(store_id) REFERENCES stores(id),
            FOREIGN KEY(product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS purchase_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            po_number TEXT UNIQUE NOT NULL,
            supplier_id INTEGER NOT NULL,
            total_amount REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'Draft' CHECK(status IN ('Draft', 'Approved', 'Dispatched', 'Received', 'Cancelled')),
            created_by TEXT NOT NULL DEFAULT 'Purchase Manager',
            approved_by TEXT,
            delivery_due TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(supplier_id) REFERENCES suppliers(id)
        );

        CREATE TABLE IF NOT EXISTS po_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            po_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            unit_price REAL NOT NULL CHECK(unit_price >= 0),
            received_quantity INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(po_id) REFERENCES purchase_orders(id) ON DELETE CASCADE,
            FOREIGN KEY(product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS goods_receipt_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            grn_number TEXT UNIQUE NOT NULL,
            po_id INTEGER,
            supplier_id INTEGER NOT NULL,
            store_id INTEGER NOT NULL DEFAULT 1,
            invoice_no TEXT,
            received_by TEXT NOT NULL DEFAULT 'Storekeeper',
            inspection_status TEXT NOT NULL DEFAULT 'PASSED' CHECK(inspection_status IN ('PENDING', 'PASSED', 'PARTIAL', 'REJECTED')),
            total_received INTEGER NOT NULL CHECK(total_received >= 0),
            total_accepted INTEGER NOT NULL CHECK(total_accepted >= 0),
            total_rejected INTEGER NOT NULL DEFAULT 0 CHECK(total_rejected >= 0),
            remarks TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(po_id) REFERENCES purchase_orders(id) ON DELETE SET NULL,
            FOREIGN KEY(supplier_id) REFERENCES suppliers(id),
            FOREIGN KEY(store_id) REFERENCES stores(id)
        );

        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            phone TEXT UNIQUE NOT NULL,
            email TEXT,
            loyalty_points INTEGER NOT NULL DEFAULT 0,
            membership_tier TEXT NOT NULL DEFAULT 'Bronze' CHECK(membership_tier IN ('Bronze', 'Silver', 'Gold', 'Platinum')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS promotions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            coupon_code TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            discount_type TEXT NOT NULL DEFAULT 'Percentage' CHECK(discount_type IN ('Percentage', 'Fixed')),
            discount_value REAL NOT NULL CHECK(discount_value > 0),
            min_purchase REAL NOT NULL DEFAULT 0,
            max_discount REAL NOT NULL DEFAULT 1000,
            usage_limit INTEGER NOT NULL DEFAULT 100,
            times_used INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS sales_invoices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_no TEXT UNIQUE NOT NULL,
            customer_id INTEGER,
            store_id INTEGER NOT NULL DEFAULT 1,
            cashier_name TEXT NOT NULL DEFAULT 'Cashier',
            subtotal REAL NOT NULL CHECK(subtotal >= 0),
            discount_amount REAL NOT NULL DEFAULT 0,
            coupon_code TEXT,
            tax_amount REAL NOT NULL DEFAULT 0,
            grand_total REAL NOT NULL CHECK(grand_total >= 0),
            payment_method TEXT NOT NULL DEFAULT 'Cash' CHECK(payment_method IN ('Cash', 'Card', 'UPI', 'Split')),
            payment_status TEXT NOT NULL DEFAULT 'Paid' CHECK(payment_status IN ('Paid', 'Refunded', 'Cancelled')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE SET NULL,
            FOREIGN KEY(store_id) REFERENCES stores(id)
        );

        CREATE TABLE IF NOT EXISTS sales_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            unit_price REAL NOT NULL CHECK(unit_price >= 0),
            tax_rate REAL NOT NULL DEFAULT 18.0,
            line_total REAL NOT NULL CHECK(line_total >= 0),
            FOREIGN KEY(invoice_id) REFERENCES sales_invoices(id) ON DELETE CASCADE,
            FOREIGN KEY(product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS returns_exchanges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            return_no TEXT UNIQUE NOT NULL,
            invoice_id INTEGER NOT NULL,
            customer_id INTEGER,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            reason TEXT NOT NULL,
            item_condition TEXT NOT NULL DEFAULT 'Defective' CHECK(item_condition IN ('Defective', 'Unopened', 'Damaged_In_Transit', 'Wrong_Item')),
            action_taken TEXT NOT NULL DEFAULT 'Refund' CHECK(action_taken IN ('Refund', 'Exchange', 'Store_Credit')),
            refund_amount REAL NOT NULL DEFAULT 0,
            approved_by TEXT NOT NULL DEFAULT 'Store Manager',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(invoice_id) REFERENCES sales_invoices(id),
            FOREIGN KEY(customer_id) REFERENCES customers(id),
            FOREIGN KEY(product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS customer_complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            complaint_no TEXT UNIQUE NOT NULL,
            customer_name TEXT NOT NULL,
            contact TEXT,
            issue_type TEXT NOT NULL,
            description TEXT NOT NULL,
            severity TEXT NOT NULL DEFAULT 'Medium' CHECK(severity IN ('Low', 'Medium', 'High', 'Critical')),
            root_cause TEXT,
            corrective_action TEXT,
            assigned_to TEXT NOT NULL DEFAULT 'Quality Manager',
            status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open', 'Under_Investigation', 'Action_Taken', 'Resolved', 'Closed')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            resolved_at TEXT
        );

        CREATE TABLE IF NOT EXISTS daily_cash_closings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            closing_date TEXT NOT NULL,
            store_id INTEGER NOT NULL DEFAULT 1,
            cashier_name TEXT NOT NULL,
            opening_cash REAL NOT NULL DEFAULT 0,
            cash_sales REAL NOT NULL DEFAULT 0,
            card_sales REAL NOT NULL DEFAULT 0,
            upi_sales REAL NOT NULL DEFAULT 0,
            expenses REAL NOT NULL DEFAULT 0,
            expected_cash REAL NOT NULL DEFAULT 0,
            actual_cash REAL NOT NULL DEFAULT 0,
            cash_variance REAL NOT NULL DEFAULT 0,
            verified_by TEXT NOT NULL DEFAULT 'Accounts Staff',
            notes TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(store_id) REFERENCES stores(id)
        );

        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_date TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL CHECK(amount > 0),
            paid_to TEXT NOT NULL,
            payment_mode TEXT NOT NULL DEFAULT 'Cash',
            approved_by TEXT NOT NULL DEFAULT 'Store Manager',
            remarks TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS platform_subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_name TEXT NOT NULL,
            plan_name TEXT NOT NULL DEFAULT 'Enterprise TQM Pro',
            max_users INTEGER NOT NULL DEFAULT 10,
            max_branches INTEGER NOT NULL DEFAULT 5,
            status TEXT NOT NULL DEFAULT 'Active',
            renewal_date TEXT NOT NULL DEFAULT '2027-11-20',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS staff_shifts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            staff_name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'Cashier',
            shift_name TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            shift_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Active'
        );
        """
    )
    # Ensure brand column exists on products
    try:
        cur.execute("ALTER TABLE products ADD COLUMN brand TEXT DEFAULT 'Generic'")
    except Exception:
        pass
    for col, defn in [
        ("email", "TEXT UNIQUE"),
        ("provider", "TEXT DEFAULT 'local'"),
        ("avatar_url", "TEXT"),
    ]:
        try:
            cur.execute(f"ALTER TABLE users ADD COLUMN {col} {defn}")
        except Exception:
            pass

    # Ensure profile columns exist
    cur.execute("PRAGMA table_info(users)")
    existing_cols = [col[1] for col in cur.fetchall()]
    profile_cols = {
        "full_name": "TEXT DEFAULT 'Ritik Kumar'",
        "age": "INTEGER DEFAULT 21",
        "mobile_no": "TEXT DEFAULT '+91 9876543210'",
        "email_verified": "INTEGER DEFAULT 1",
        "mobile_verified": "INTEGER DEFAULT 1",
        "avatar_path": "TEXT DEFAULT ''",
        "status": "TEXT DEFAULT 'Active'",
        "status_reason": "TEXT DEFAULT ''",
        "created_at": "TEXT DEFAULT ''",
        "session_version": "INTEGER DEFAULT 1",
    }
    for col_name, col_def in profile_cols.items():
        if col_name not in existing_cols:
            cur.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")

    # Seed initial accounts ONLY if users table is completely empty (first-time database setup)
    # This prevents any deleted user (e.g. ritikkumarhempur5) from ever resurrecting on server restart
    user_count = cur.execute("SELECT count(*) FROM users").fetchone()[0]
    if user_count == 0:
        cur.execute(
            "INSERT INTO users(username,password,role,email,provider,full_name,avatar_path) "
            "VALUES('prariti','Rp@12345678','Admin','admin@amrapali.ac.in','local','Ritik Kardam','/static/uploads/avatars/admin_profile.png')"
        )
        cur.execute(
            "INSERT INTO users(username,password,role,email,provider,full_name) "
            "VALUES('member','member123','Member','member@amrapali.ac.in','local','Ritik Kumar Kardam')"
        )
        cur.execute(
            "INSERT INTO users(username,password,role,email,provider,full_name) "
            "VALUES('ritik','ritik123','Member','ritikkumar2520301005@gmail.com','google','Ritik Kumar')"
        )

    # Ensure audit_log timestamps are stored in Indian Standard Time (IST, UTC+05:30)
    cur.execute("CREATE TABLE IF NOT EXISTS system_settings (key TEXT PRIMARY KEY, value TEXT)")
    ist_migrated = cur.execute("SELECT value FROM system_settings WHERE key = 'audit_ist_migrated'").fetchone()
    if not ist_migrated:
        cur.execute("UPDATE audit_log SET created_at = datetime(created_at, '+5 hours', '30 minutes') WHERE created_at LIKE '2026-%'")
        cur.execute("INSERT OR REPLACE INTO system_settings(key, value) VALUES('audit_ist_migrated', '1')")

    # Upgrade/rename old 'admin' account to 'prariti' with password 'Rp@12345678'
    cur.execute(
        "UPDATE users SET username = 'prariti', password = 'Rp@12345678', full_name = 'Ritik Kardam', "
        "avatar_path = '/static/uploads/avatars/admin_profile.png' WHERE username = 'admin'"
    )
    # Ensure any residual 'admin' account is completely removed if 'prariti' exists
    cur.execute("DELETE FROM users WHERE username = 'admin' AND EXISTS (SELECT 1 FROM users WHERE username = 'prariti')")

    # Ensure prariti has correct credentials and avatar
    cur.execute(
        "UPDATE users SET password = 'Rp@12345678', full_name = 'Ritik Kardam', "
        "avatar_path = '/static/uploads/avatars/admin_profile.png' WHERE username = 'prariti'"
    )
    # Update past audit logs mapping 'admin' to 'prariti'
    cur.execute("UPDATE audit_log SET username = 'prariti' WHERE username = 'admin'")

    # Sync custom profile settings from data/user_profiles.json if present
    profile_json = DB_PATH.parent / "user_profiles.json"
    if profile_json.exists():
        try:
            import json
            with open(profile_json, "r", encoding="utf-8") as pf:
                saved_profiles = json.load(pf)
            for uname, pdata in saved_profiles.items():
                cur.execute(
                    """
                    UPDATE users
                    SET full_name = COALESCE(?, full_name),
                        age = COALESCE(?, age),
                        mobile_no = COALESCE(?, mobile_no),
                        avatar_path = CASE WHEN ? != '' THEN ? ELSE avatar_path END
                    WHERE LOWER(username) = LOWER(?)
                    """,
                    (pdata.get("full_name"), pdata.get("age"), pdata.get("mobile_no"), pdata.get("avatar_path", ""), pdata.get("avatar_path", ""), uname),
                )
        except Exception:
            pass

    conn.commit()
    conn.close()


def seed_demo() -> None:
    """Insert stable demonstration data only when it is missing."""
    init_db()
    conn = get_conn()
    cur = conn.cursor()

    categories = ["Electronics", "Stationery", "Networking", "Accessories"]
    for category in categories:
        cur.execute("INSERT OR IGNORE INTO categories(name) VALUES(?)", (category,))

    suppliers = [
        ("TechSource India", "9876543210", "sales@techsource.example", "Dehradun"),
        ("OfficePro Supplies", "9876501234", "officepro@example", "Haridwar"),
        ("NetLink Systems", "9811122233", "contact@netlink.example", "Delhi"),
    ]
    for supplier in suppliers:
        cur.execute("SELECT id FROM suppliers WHERE name=?", (supplier[0],))
        if cur.fetchone() is None:
            cur.execute(
                "INSERT INTO suppliers(name,phone,email,address) VALUES(?,?,?,?)",
                supplier,
            )

    categories_by_name = {
        row["name"]: row["id"]
        for row in cur.execute("SELECT id,name FROM categories")
    }
    suppliers_by_name = {
        row["name"]: row["id"]
        for row in cur.execute("SELECT id,name FROM suppliers")
    }

    products = [
        (
            "ITM-1001",
            "Wireless Mouse",
            categories_by_name["Accessories"],
            suppliers_by_name["TechSource India"],
            34,
            10,
            799,
            "Active",
        ),
        (
            "ITM-1002",
            "USB Keyboard",
            categories_by_name["Accessories"],
            suppliers_by_name["TechSource India"],
            8,
            10,
            999,
            "Active",
        ),
        (
            "ITM-1003",
            "A4 Printer Paper",
            categories_by_name["Stationery"],
            suppliers_by_name["OfficePro Supplies"],
            120,
            30,
            320,
            "Active",
        ),
        (
            "ITM-1004",
            "Ethernet Cable",
            categories_by_name["Networking"],
            suppliers_by_name["NetLink Systems"],
            52,
            15,
            180,
            "Active",
        ),
        (
            "ITM-1005",
            "Wi-Fi Router",
            categories_by_name["Networking"],
            suppliers_by_name["NetLink Systems"],
            5,
            8,
            2499,
            "Active",
        ),
    ]

    for product in products:
        cur.execute("SELECT id FROM products WHERE sku=?", (product[0],))
        if cur.fetchone() is None:
            cur.execute(
                """
                INSERT INTO products(
                    sku,name,category_id,supplier_id,quantity,reorder_level,price,status
                ) VALUES(?,?,?,?,?,?,?,?)
                """,
                product,
            )

    _seed_tqm_demo(cur)
    _seed_stakeholder_demo(cur)

    conn.commit()
    conn.close()


def _seed_tqm_demo(cur) -> None:
    """Populate TQM artifacts, inspection logs, and supplier ratings if empty."""
    import csv
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    art = root / "artifacts"

    # 1. Defect Log (Pareto Analysis source)
    cur.execute("SELECT COUNT(*) FROM defect_log_records")
    if cur.fetchone()[0] == 0:
        defect_file = art / "defect_log.csv"
        if defect_file.exists():
            with open(defect_file, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    cur.execute(
                        """
                        INSERT INTO defect_log_records(defect_type, frequency, cumulative_pct, category)
                        VALUES(?, ?, ?, 'Navigation')
                        """,
                        (row["Defect Type"], int(row["Frequency"]), float(row["Cumulative %"])),
                    )
        else:
            default_defects = [
                ("No clear return path", 14, 28.0),
                ("Module hidden from nav", 10, 48.0),
                ("Too many clicks", 8, 64.0),
                ("Shortcut unavailable", 6, 76.0),
                ("Breadcrumb absent", 5, 86.0),
                ("Inconsistent labels", 3, 92.0),
                ("Dashboard tile unclear", 2, 96.0),
                ("Other", 2, 100.0),
            ]
            for name, freq, cum in default_defects:
                cur.execute(
                    "INSERT INTO defect_log_records(defect_type, frequency, cumulative_pct) VALUES(?,?,?)",
                    (name, freq, cum),
                )

    # 2. FMEA Matrix
    cur.execute("SELECT COUNT(*) FROM fmea_records")
    if cur.fetchone()[0] == 0:
        fmea_file = art / "fmea_matrix.csv"
        if fmea_file.exists():
            with open(fmea_file, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    s = int(row["Severity"])
                    o = int(row["Occurrence"])
                    d = int(row["Detection"])
                    rpn = int(row["RPN"])
                    cur.execute(
                        """
                        INSERT INTO fmea_records(
                            failure_mode, cause, effect, severity, occurrence, detection, rpn,
                            recommended_action, action_taken
                        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            row["Failure Mode"],
                            row["Cause"],
                            row["Effect"],
                            s,
                            o,
                            d,
                            rpn,
                            "Implement Q14 design standard",
                            "Resolved in Q14 UI release",
                        ),
                    )

    # 3. PDCA Log
    cur.execute("SELECT COUNT(*) FROM pdca_records")
    if cur.fetchone()[0] == 0:
        pdca_file = art / "pdca_log.csv"
        if pdca_file.exists():
            with open(pdca_file, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    cur.execute(
                        """
                        INSERT INTO pdca_records(phase, action, evidence, owner, status)
                        VALUES(?, ?, ?, ?, ?)
                        """,
                        (
                            row["Phase"],
                            row["Action"],
                            row["Evidence"],
                            row.get("Owner", "Ritik Kumar"),
                            row.get("Status", "Complete"),
                        ),
                    )

    # 4. Supplier Vendor Ratings
    cur.execute("SELECT COUNT(*) FROM vendor_ratings")
    if cur.fetchone()[0] == 0:
        suppliers = cur.execute("SELECT id, name FROM suppliers").fetchall()
        default_ratings = {
            "TechSource India": (96.5, 94.0, 98.0, "Grade A - Preferred Electronic Accessories Vendor"),
            "OfficePro Supplies": (98.0, 97.5, 99.0, "Grade A+ - ISO 9001 Certified Stationery Supplier"),
            "NetLink Systems": (89.0, 85.0, 91.0, "Grade B - Monitored Networking Vendor (Lead-time review required)"),
        }
        for s_id, s_name in suppliers:
            if s_name in default_ratings:
                q, d, c, note = default_ratings[s_name]
                cur.execute(
                    """
                    INSERT INTO vendor_ratings(supplier_id, quality_score, delivery_score, compliance_score, evaluation_notes)
                    VALUES(?, ?, ?, ?, ?)
                    """,
                    (s_id, q, d, c, note),
                )

    # 5. Incoming Quality Inspections (GRN Quality Control)
    cur.execute("SELECT COUNT(*) FROM inspection_records")
    if cur.fetchone()[0] == 0:
        products = {row["sku"]: row["id"] for row in cur.execute("SELECT id, sku FROM products")}
        suppliers = {row["name"]: row["id"] for row in cur.execute("SELECT id, name FROM suppliers")}
        sample_inspections = [
            (
                "LOT-2026-A101",
                products.get("ITM-1001", 1),
                suppliers.get("TechSource India", 1),
                25,
                0,
                "None",
                "PASSED",
                "Ritik Kumar",
                "AQL 0.65 Level II sampling passed. Zero defects observed.",
            ),
            (
                "LOT-2026-A102",
                products.get("ITM-1002", 2),
                suppliers.get("TechSource India", 1),
                15,
                1,
                "Key switch minor friction",
                "PASSED",
                "Ritik Kumar",
                "Minor cosmetic/tactile defect within allowable statistical limit.",
            ),
            (
                "LOT-2026-B201",
                products.get("ITM-1005", 5),
                suppliers.get("NetLink Systems", 3),
                10,
                2,
                "Firmware handshake latency",
                "QUARANTINE",
                "Ritik Kumar",
                "Defect rate 20% exceeds critical threshold. Batch isolated for vendor RMA review.",
            ),
            (
                "LOT-2026-C301",
                products.get("ITM-1003", 3),
                suppliers.get("OfficePro Supplies", 2),
                50,
                0,
                "None",
                "PASSED",
                "Ritik Kumar",
                "Paper brightness 98% ISO, 80 GSM certified by lab test.",
            ),
        ]
        for item in sample_inspections:
            cur.execute(
                """
                INSERT INTO inspection_records(
                    lot_number, product_id, supplier_id, sample_size, defects_found,
                    defect_type, inspection_status, inspector_name, remarks
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                item,
            )


def _seed_stakeholder_demo(cur) -> None:
    """Populate initial stores, inventory distribution, purchase orders, sales, and TQM requirements data."""
    # 1. Stores
    cur.execute("SELECT COUNT(*) FROM stores")
    if cur.fetchone()[0] == 0:
        stores = [
            ("CWH-01", "Central Logistics Warehouse", "Industrial Area, Dehradun", 1),
            ("STR-01", "Campus Retail & Academic Store", "Amrapali University, Haldwani", 1),
            ("STR-02", "Engineering Lab Supply Hub", "Block B, Haldwani", 1),
        ]
        cur.executemany("INSERT INTO stores(code, name, location, is_active) VALUES(?,?,?,?)", stores)

    # 2. Brands & Update Products
    cur.execute("SELECT COUNT(*) FROM brands")
    if cur.fetchone()[0] == 0:
        brands = ["Logitech", "HP", "JK Paper", "D-Link", "TP-Link", "Dell"]
        for b in brands:
            cur.execute("INSERT OR IGNORE INTO brands(name) VALUES(?)", (b,))

    brand_map = {
        "ITM-1001": "Logitech",
        "ITM-1002": "Logitech",
        "ITM-1003": "JK Paper",
        "ITM-1004": "D-Link",
        "ITM-1005": "TP-Link",
    }
    for sku, bname in brand_map.items():
        cur.execute("UPDATE products SET brand=? WHERE sku=? AND (brand IS NULL OR brand='Generic')", (bname, sku))

    # 3. Store-wise Inventory Distribution
    cur.execute("SELECT COUNT(*) FROM store_inventory")
    if cur.fetchone()[0] == 0:
        products = cur.execute("SELECT id, sku, quantity FROM products").fetchall()
        for p in products:
            p_id, p_sku, total_q = p[0], p[1], p[2]
            # Split quantity across stores
            q1 = max(1, int(total_q * 0.5))
            q2 = max(1, int(total_q * 0.35))
            q3 = max(0, total_q - q1 - q2)
            cur.execute("INSERT OR IGNORE INTO store_inventory(store_id, product_id, quantity) VALUES(1, ?, ?)", (p_id, q1))
            cur.execute("INSERT OR IGNORE INTO store_inventory(store_id, product_id, quantity) VALUES(2, ?, ?)", (p_id, q2))
            cur.execute("INSERT OR IGNORE INTO store_inventory(store_id, product_id, quantity) VALUES(3, ?, ?)", (p_id, q3))

    # 4. Customers & Loyalty Accounts
    cur.execute("SELECT COUNT(*) FROM customers")
    if cur.fetchone()[0] == 0:
        customers = [
            ("CUST-101", "Rahul Sharma", "+91 9876500001", "rahul.sharma@example.com", 250, "Silver"),
            ("CUST-102", "Pooja Verma", "+91 9876500002", "pooja.verma@example.com", 580, "Gold"),
            ("CUST-103", "Amit Rawat", "+91 9876500003", "amit.rawat@example.com", 50, "Bronze"),
        ]
        for code, name, phone, email, pts, tier in customers:
            cur.execute(
                "INSERT INTO customers(customer_code, name, phone, email, loyalty_points, membership_tier) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                (code, name, phone, email, pts, tier),
            )

    # 5. Promotions & Discount Coupons
    cur.execute("SELECT COUNT(*) FROM promotions")
    if cur.fetchone()[0] == 0:
        promotions = [
            ("WELCOME10", "New Customer 10% Welcome Discount", "Percentage", 10.0, 500, 200, 100, 14, 1),
            ("FESTIVE50", "Campus Festive Season Flat ₹50 Off", "Fixed", 50.0, 400, 50, 150, 28, 1),
            ("TECH15", "Student Tech Club 15% Academic Discount", "Percentage", 15.0, 1000, 500, 50, 8, 1),
        ]
        cur.executemany(
            "INSERT INTO promotions(coupon_code, title, discount_type, discount_value, min_purchase, "
            "max_discount, usage_limit, times_used, is_active) VALUES(?,?,?,?,?,?,?,?,?)",
            promotions,
        )

    # 6. Purchase Orders & PO Items
    cur.execute("SELECT COUNT(*) FROM purchase_orders")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO purchase_orders(po_number, supplier_id, total_amount, status, created_by, approved_by, delivery_due) "
            "VALUES('PO-2026-001', 1, 39950.0, 'Received', 'Purchase Manager', 'Faculty Admin', '2026-11-05')"
        )
        po1_id = cur.lastrowid
        cur.execute("INSERT INTO po_items(po_id, product_id, quantity, unit_price, received_quantity) VALUES(?, 1, 50, 799.0, 50)", (po1_id,))

        cur.execute(
            "INSERT INTO purchase_orders(po_number, supplier_id, total_amount, status, created_by, approved_by, delivery_due) "
            "VALUES('PO-2026-002', 3, 12495.0, 'Approved', 'Purchase Manager', 'Faculty Admin', '2026-11-30')"
        )
        po2_id = cur.lastrowid
        cur.execute("INSERT INTO po_items(po_id, product_id, quantity, unit_price, received_quantity) VALUES(?, 5, 5, 2499.0, 0)", (po2_id,))

        cur.execute(
            "INSERT INTO purchase_orders(po_number, supplier_id, total_amount, status, created_by, approved_by, delivery_due) "
            "VALUES('PO-2026-003', 2, 16000.0, 'Draft', 'Purchase Manager', NULL, '2026-12-05')"
        )
        po3_id = cur.lastrowid
        cur.execute("INSERT INTO po_items(po_id, product_id, quantity, unit_price, received_quantity) VALUES(?, 3, 50, 320.0, 0)", (po3_id,))

    # 7. Goods Receipt Notes (GRN)
    cur.execute("SELECT COUNT(*) FROM goods_receipt_notes")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO goods_receipt_notes(grn_number, po_id, supplier_id, store_id, invoice_no, received_by, "
            "inspection_status, total_received, total_accepted, total_rejected, remarks) "
            "VALUES('GRN-2026-001', 1, 1, 1, 'INV-TS-9981', 'Storekeeper', 'PASSED', 50, 48, 2, "
            "'AQL Level II inspection verified. 2 units rejected for transit carton denting and credited back.')"
        )

    # 8. Sales Invoices & Line Items
    cur.execute("SELECT COUNT(*) FROM sales_invoices")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO sales_invoices(invoice_no, customer_id, store_id, cashier_name, subtotal, discount_amount, "
            "coupon_code, tax_amount, grand_total, payment_method, payment_status) "
            "VALUES('INV-2026-1001', 1, 2, 'Cashier', 1798.0, 179.80, 'WELCOME10', 291.28, 1909.48, 'UPI', 'Paid')"
        )
        inv1_id = cur.lastrowid
        cur.execute("INSERT INTO sales_items(invoice_id, product_id, quantity, unit_price, tax_rate, line_total) VALUES(?, 1, 1, 799.0, 18.0, 942.82)", (inv1_id,))
        cur.execute("INSERT INTO sales_items(invoice_id, product_id, quantity, unit_price, tax_rate, line_total) VALUES(?, 2, 1, 999.0, 18.0, 1178.82)", (inv1_id,))

        cur.execute(
            "INSERT INTO sales_invoices(invoice_no, customer_id, store_id, cashier_name, subtotal, discount_amount, "
            "coupon_code, tax_amount, grand_total, payment_method, payment_status) "
            "VALUES('INV-2026-1002', 2, 2, 'Cashier', 2499.0, 0.0, '', 449.82, 2948.82, 'Card', 'Paid')"
        )
        inv2_id = cur.lastrowid
        cur.execute("INSERT INTO sales_items(invoice_id, product_id, quantity, unit_price, tax_rate, line_total) VALUES(?, 5, 1, 2499.0, 18.0, 2948.82)", (inv2_id,))

        cur.execute(
            "INSERT INTO sales_invoices(invoice_no, customer_id, store_id, cashier_name, subtotal, discount_amount, "
            "coupon_code, tax_amount, grand_total, payment_method, payment_status) "
            "VALUES('INV-2026-1003', NULL, 2, 'Cashier', 640.0, 0.0, '', 115.20, 755.20, 'Cash', 'Paid')"
        )
        inv3_id = cur.lastrowid
        cur.execute("INSERT INTO sales_items(invoice_id, product_id, quantity, unit_price, tax_rate, line_total) VALUES(?, 3, 2, 320.0, 18.0, 755.20)", (inv3_id,))

    # 9. Returns & Exchanges
    cur.execute("SELECT COUNT(*) FROM returns_exchanges")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO returns_exchanges(return_no, invoice_id, customer_id, product_id, quantity, reason, "
            "item_condition, action_taken, refund_amount, approved_by) "
            "VALUES('RET-2026-001', 1, 1, 1, 1, 'Scroll wheel microswitch intermittent', 'Defective', 'Refund', 799.0, 'Store Manager')"
        )

    # 10. Inter-Store Stock Transfers
    cur.execute("SELECT COUNT(*) FROM stock_transfers")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO stock_transfers(transfer_no, from_store_id, to_store_id, product_id, quantity, status, "
            "requested_by, approved_by, notes) "
            "VALUES('TRF-2026-001', 1, 2, 3, 40, 'Received', 'Storekeeper', 'Store Manager', 'Replenishment for university midterm exam printing')"
        )
        cur.execute(
            "INSERT INTO stock_transfers(transfer_no, from_store_id, to_store_id, product_id, quantity, status, "
            "requested_by, approved_by, notes) "
            "VALUES('TRF-2026-002', 1, 3, 4, 20, 'Dispatched', 'Storekeeper', 'Store Manager', 'Block B Network Lab cabling upgrade')"
        )

    # 11. Physical Stock Reconciliation / Count
    cur.execute("SELECT COUNT(*) FROM physical_stock_counts")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO physical_stock_counts(audit_no, store_id, product_id, system_quantity, physical_quantity, "
            "variance, reason, auditor, status) "
            "VALUES('AUD-2026-001', 2, 1, 34, 34, 0, 'Monthly cyclic count verified 100% matched', 'Quality Auditor', 'Approved')"
        )
        cur.execute(
            "INSERT INTO physical_stock_counts(audit_no, store_id, product_id, system_quantity, physical_quantity, "
            "variance, reason, auditor, status) "
            "VALUES('AUD-2026-002', 1, 2, 8, 8, 0, 'High-value item zero variance audit', 'Quality Auditor', 'Approved')"
        )

    # 12. Customer Quality Complaints & CAPA
    cur.execute("SELECT COUNT(*) FROM customer_complaints")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO customer_complaints(complaint_no, customer_name, contact, issue_type, description, severity, "
            "root_cause, corrective_action, assigned_to, status, resolved_at) "
            "VALUES('CMP-2026-01', 'Pooja Verma', '+91 9876500002', 'Logistics Delay', "
            "'A4 Paper shipment arrived 3 days behind promised schedule', 'Medium', "
            "'Supplier Haridwar courier routing bottleneck', "
            "'Implemented 5-day safety buffer and established primary/secondary dual courier policy', "
            "'Quality Manager', 'Resolved', datetime('now', '-2 days'))"
        )
        cur.execute(
            "INSERT INTO customer_complaints(complaint_no, customer_name, contact, issue_type, description, severity, "
            "root_cause, corrective_action, assigned_to, status) "
            "VALUES('CMP-2026-02', 'Amit Rawat', '+91 9876500003', 'Defective Packaging', "
            "'USB keyboard outer carton arrived crushed', 'Low', "
            "'Single-ply shrink wrap without reinforced corners', "
            "'Mandated 5-ply double-wall outer carton with corner edge protectors', "
            "'Quality Manager', 'Action_Taken')"
        )

    # 13. Daily Cash Closings
    cur.execute("SELECT COUNT(*) FROM daily_cash_closings")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO daily_cash_closings(closing_date, store_id, cashier_name, opening_cash, cash_sales, card_sales, "
            "upi_sales, expenses, expected_cash, actual_cash, cash_variance, verified_by, notes) "
            "VALUES(date('now'), 2, 'Cashier', 2000.0, 755.20, 2948.82, 1909.48, 200.0, 2555.20, 2555.20, 0.0, "
            "'Accounts Staff', 'Daily cash register balanced with zero discrepancy.')"
        )

    # 14. Expenses
    cur.execute("SELECT COUNT(*) FROM expenses")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO expenses(expense_date, category, amount, paid_to, payment_mode, approved_by, remarks) "
            "VALUES(date('now'), 'Store Packaging', 200.0, 'City Packaging Mart', 'Cash', 'Store Manager', "
            "'Bubble wrap and packing tape for student parcel dispatch')"
        )

    # 15. Platform Subscriptions & Staff Shifts
    cur.execute("SELECT COUNT(*) FROM platform_subscriptions")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO platform_subscriptions(business_name, plan_name, max_users, max_branches, status, renewal_date) "
            "VALUES('Amrapali University Logistics & Retail ERP', 'Enterprise TQM Multi-Store', 25, 5, 'Active', '2027-11-20')"
        )

    cur.execute("SELECT COUNT(*) FROM staff_shifts")
    if cur.fetchone()[0] == 0:
        shifts = [
            ("Ritik Kumar", "Cashier", "Morning Shift", "08:00", "16:00", "2026-11-11", "Active"),
            ("Ritik Kardam", "Store Manager", "General Shift", "09:00", "18:00", "2026-11-11", "Active"),
            ("Storekeeper Staff", "Storekeeper", "Warehouse Shift", "07:30", "15:30", "2026-11-11", "Active"),
        ]
        cur.executemany("INSERT INTO staff_shifts(staff_name, role, shift_name, start_time, end_time, shift_date, status) VALUES(?,?,?,?,?,?,?)", shifts)


