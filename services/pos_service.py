"""Sales, POS Billing, Payments & Returns Management Service (M02, M03, M04, M07)."""

import json
from typing import Dict, List, Any, Optional
from database.db import get_conn


class POSService:
    @staticmethod
    def get_pos_products() -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT p.id, p.sku, p.name, p.price, p.quantity, p.reorder_level,
                   COALESCE(c.name, 'Uncategorized') AS category,
                   COALESCE(p.brand, 'Generic') AS brand
            FROM products p
            LEFT JOIN categories c ON p.category_id = c.id
            WHERE p.status = 'Active'
            ORDER BY p.name ASC
            """
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def get_customers() -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        rows = cur.execute("SELECT * FROM customers ORDER BY name ASC").fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def get_promotions(include_inactive: bool = False) -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        sql = "SELECT * FROM promotions" if include_inactive else "SELECT * FROM promotions WHERE is_active = 1"
        sql += " ORDER BY id DESC"
        rows = cur.execute(sql).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def validate_coupon(coupon_code: str, subtotal: float) -> Dict[str, Any]:
        """Poka-Yoke coupon validation against DB rules, min purchase, and usage limit."""
        code = (coupon_code or "").strip().upper()
        if not code:
            return {"valid": False, "error": "Please enter a coupon code."}

        conn = get_conn()
        promo = conn.execute(
            "SELECT * FROM promotions WHERE coupon_code = ?",
            (code,),
        ).fetchone()
        conn.close()

        if not promo:
            return {"valid": False, "error": f"Coupon '{code}' not found."}
        if not promo["is_active"]:
            return {"valid": False, "error": f"Coupon '{code}' is inactive/expired."}
        if promo["times_used"] >= promo["usage_limit"]:
            return {"valid": False, "error": f"Coupon '{code}' has reached its maximum usage limit ({promo['usage_limit']})."}
        if subtotal < promo["min_purchase"]:
            return {
                "valid": False,
                "error": f"Minimum purchase of ₹{promo['min_purchase']:,.2f} required for '{code}'.",
            }

        if promo["discount_type"] == "Percentage":
            calc_disc = (subtotal * promo["discount_value"]) / 100.0
            disc_amt = round(min(calc_disc, promo["max_discount"]), 2)
        else:
            disc_amt = round(min(promo["discount_value"], subtotal), 2)

        return {
            "valid": True,
            "coupon_code": promo["coupon_code"],
            "title": promo["title"],
            "discount_type": promo["discount_type"],
            "discount_value": promo["discount_value"],
            "max_discount": promo["max_discount"],
            "min_purchase": promo["min_purchase"],
            "discount_amount": disc_amt,
        }

    @staticmethod
    def create_sale(
        items: List[Dict[str, Any]],
        customer_id: Optional[int] = None,
        store_id: int = 1,
        coupon_code: str = "",
        payment_method: str = "Cash",
        cashier_name: str = "Cashier",
        redeem_points: int = 0,
    ) -> Dict[str, Any]:
        """Poka-Yoke protected sales checkout with tax calculation and stock deduction."""
        if not items:
            return {"success": False, "error": "Cart is empty. Add at least one product."}

        conn = get_conn()
        cur = conn.cursor()

        # Step 1: Validate stock for all items (Prevent negative stock)
        subtotal = 0.0
        validated_items = []
        for itm in items:
            p_id = itm["product_id"]
            qty = int(itm["quantity"])
            if qty <= 0:
                conn.close()
                return {"success": False, "error": "Invalid quantity entered."}

            prod = cur.execute("SELECT id, sku, name, price, quantity FROM products WHERE id = ?", (p_id,)).fetchone()
            if not prod:
                conn.close()
                return {"success": False, "error": f"Product ID {p_id} not found."}

            if prod["quantity"] < qty:
                conn.close()
                return {
                    "success": False,
                    "error": f"Poka-Yoke Alert: Insufficient stock for '{prod['name']}'. Available: {prod['quantity']}, Requested: {qty}.",
                }

            line_sub = round(prod["price"] * qty, 2)
            subtotal += line_sub
            validated_items.append({"prod": prod, "qty": qty, "price": prod["price"], "sub": line_sub})

        # Step 2: Validate & apply coupon discount (Poka-Yoke limits checked)
        discount_amount = 0.0
        applied_coupon = ""
        if coupon_code:
            promo = cur.execute(
                "SELECT * FROM promotions WHERE coupon_code = ? AND is_active = 1 AND times_used < usage_limit",
                (coupon_code.strip().upper(),),
            ).fetchone()
            if promo and subtotal >= promo["min_purchase"]:
                if promo["discount_type"] == "Percentage":
                    calc_disc = (subtotal * promo["discount_value"]) / 100.0
                    discount_amount = min(calc_disc, promo["max_discount"])
                else:
                    discount_amount = min(promo["discount_value"], subtotal)
                applied_coupon = promo["coupon_code"]
                cur.execute("UPDATE promotions SET times_used = times_used + 1 WHERE id = ?", (promo["id"],))

        # Step 2B: Validate & apply customer loyalty point redemption (1 pt = ₹1)
        redeemed = 0
        if customer_id and int(redeem_points or 0) > 0:
            req_pts = int(redeem_points)
            cust = cur.execute("SELECT loyalty_points FROM customers WHERE id = ?", (customer_id,)).fetchone()
            if cust and cust["loyalty_points"] >= req_pts:
                max_redeemable = int(max(0.0, subtotal - discount_amount))
                redeemed = min(req_pts, max_redeemable)
                discount_amount = round(discount_amount + redeemed, 2)
                cur.execute("UPDATE customers SET loyalty_points = loyalty_points - ? WHERE id = ?", (redeemed, customer_id))
            else:
                conn.close()
                return {"success": False, "error": "Poka-Yoke Alert: Insufficient loyalty points for redemption."}

        taxable_amount = max(0.0, subtotal - discount_amount)
        # 18% standard GST
        tax_amount = round(taxable_amount * 0.18, 2)
        grand_total = round(taxable_amount + tax_amount, 2)

        # Step 3: Generate Invoice Number
        from datetime import datetime
        inv_no = f"INV-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        cur.execute(
            """
            INSERT INTO sales_invoices(
                invoice_no, customer_id, store_id, cashier_name, subtotal,
                discount_amount, coupon_code, tax_amount, grand_total,
                payment_method, payment_status
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Paid')
            """,
            (
                inv_no, customer_id, store_id, cashier_name, subtotal,
                discount_amount, applied_coupon, tax_amount, grand_total,
                payment_method,
            ),
        )
        invoice_id = cur.lastrowid

        # Step 4: Record Line Items & Deduct Inventory
        for v in validated_items:
            cur.execute(
                """
                INSERT INTO sales_items(invoice_id, product_id, quantity, unit_price, tax_rate, line_total)
                VALUES(?, ?, ?, ?, 18.0, ?)
                """,
                (invoice_id, v["prod"]["id"], v["qty"], v["price"], v["sub"]),
            )
            # Deduct from products master
            cur.execute("UPDATE products SET quantity = quantity - ? WHERE id = ?", (v["qty"], v["prod"]["id"]))
            # Deduct from store inventory if exists
            cur.execute(
                "UPDATE store_inventory SET quantity = MAX(0, quantity - ?) WHERE store_id = ? AND product_id = ?",
                (v["qty"], store_id, v["prod"]["id"]),
            )
            # Log stock movement OUT
            cur.execute(
                "INSERT INTO stock_movements(product_id, movement_type, quantity, note) VALUES(?, 'OUT', ?, ?)",
                (v["prod"]["id"], v["qty"], f"POS Sale {inv_no}"),
            )

        # Step 5: Reward Loyalty Points to Customer
        if customer_id:
            points_earned = int(grand_total // 100)
            if points_earned > 0:
                cur.execute("UPDATE customers SET loyalty_points = loyalty_points + ? WHERE id = ?", (points_earned, customer_id))

        # Step 6: Audit Log
        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'POS_SALE', 'Invoice', ?)",
            (cashier_name, f"Generated bill {inv_no} for ₹{grand_total:,.2f} via {payment_method}"),
        )

        conn.commit()
        conn.close()

        return {
            "success": True,
            "invoice_no": inv_no,
            "grand_total": grand_total,
            "subtotal": subtotal,
            "discount_amount": discount_amount,
            "tax_amount": tax_amount,
        }

    @staticmethod
    def get_invoices(limit: int = 30) -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT s.*, COALESCE(c.name, 'Walk-in Customer') AS customer_name,
                   COALESCE(c.phone, '') AS customer_phone,
                   st.name AS store_name
            FROM sales_invoices s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN stores st ON s.store_id = st.id
            ORDER BY s.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def get_invoice_details(invoice_no: str) -> Optional[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        inv = cur.execute(
            """
            SELECT s.*, COALESCE(c.name, 'Walk-in Customer') AS customer_name,
                   COALESCE(c.phone, '') AS customer_phone,
                   st.name AS store_name
            FROM sales_invoices s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN stores st ON s.store_id = st.id
            WHERE s.invoice_no = ?
            """,
            (invoice_no,),
        ).fetchone()

        if not inv:
            conn.close()
            return None

        items = cur.execute(
            """
            SELECT si.*, p.name AS product_name, p.sku
            FROM sales_items si
            JOIN products p ON si.product_id = p.id
            WHERE si.invoice_id = ?
            """,
            (inv["id"],),
        ).fetchall()
        conn.close()

        res = dict(inv)
        res["items"] = [dict(i) for i in items]
        return res

    @staticmethod
    def process_customer_return(
        invoice_no: str,
        product_id: int,
        quantity: int,
        reason: str,
        item_condition: str = "Defective",
        action_taken: str = "Refund",
        approved_by: str = "Store Manager",
    ) -> Dict[str, Any]:
        """Poka-Yoke protected return & exchange against verified original bill."""
        conn = get_conn()
        cur = conn.cursor()

        inv = cur.execute("SELECT * FROM sales_invoices WHERE invoice_no = ?", (invoice_no,)).fetchone()
        if not inv:
            conn.close()
            return {"success": False, "error": f"Original invoice '{invoice_no}' not found in system records."}

        # Validate product was in this invoice
        item = cur.execute(
            "SELECT * FROM sales_items WHERE invoice_id = ? AND product_id = ?",
            (inv["id"], product_id),
        ).fetchone()
        if not item:
            conn.close()
            return {"success": False, "error": "This item was not part of the original invoice."}

        # Validate quantity returned <= purchased
        if quantity <= 0 or quantity > item["quantity"]:
            conn.close()
            return {"success": False, "error": f"Invalid return quantity. Purchased: {item['quantity']}, Requested: {quantity}."}

        # Prevent duplicate returns exceeding purchased
        already_returned = cur.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM returns_exchanges WHERE invoice_id = ? AND product_id = ?",
            (inv["id"], product_id),
        ).fetchone()[0]

        if already_returned + quantity > item["quantity"]:
            conn.close()
            return {
                "success": False,
                "error": f"Poka-Yoke Alert: Cannot return {quantity} units. Already returned: {already_returned} out of {item['quantity']}.",
            }

        refund_amt = round(item["unit_price"] * quantity * 1.18, 2)
        from datetime import datetime
        ret_no = f"RET-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        cur.execute(
            """
            INSERT INTO returns_exchanges(
                return_no, invoice_id, customer_id, product_id, quantity,
                reason, item_condition, action_taken, refund_amount, approved_by
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ret_no, inv["id"], inv["customer_id"], product_id, quantity,
                reason, item_condition, action_taken, refund_amt, approved_by,
            ),
        )

        # If unopened/resalable, restore inventory; if defective, log movement to quarantine
        if item_condition == "Unopened":
            cur.execute("UPDATE products SET quantity = quantity + ? WHERE id = ?", (quantity, product_id))
            cur.execute(
                "INSERT INTO stock_movements(product_id, movement_type, quantity, note) VALUES(?, 'IN', ?, ?)",
                (product_id, quantity, f"Customer Return {ret_no} (Restocked)"),
            )
        else:
            cur.execute(
                "INSERT INTO stock_movements(product_id, movement_type, quantity, note) VALUES(?, 'OUT', ?, ?)",
                (product_id, quantity, f"Customer Return {ret_no} (Quarantine: {item_condition})"),
            )

        cur.execute("UPDATE sales_invoices SET payment_status = 'Refunded' WHERE id = ?", (inv["id"],))

        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'CUSTOMER_RETURN', 'Returns', ?)",
            (approved_by, f"Processed {action_taken} {ret_no} for invoice {invoice_no} (₹{refund_amt:,.2f})"),
        )

        conn.commit()
        conn.close()

        return {
            "success": True,
            "return_no": ret_no,
            "refund_amount": refund_amt,
            "action_taken": action_taken,
        }

    @staticmethod
    def get_returns(limit: int = 20) -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT r.*, p.name AS product_name, p.sku, s.invoice_no,
                   COALESCE(c.name, 'Customer') AS customer_name
            FROM returns_exchanges r
            JOIN products p ON r.product_id = p.id
            JOIN sales_invoices s ON r.invoice_id = s.id
            LEFT JOIN customers c ON r.customer_id = c.id
            ORDER BY r.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def get_daily_closing_summary(target_date: str) -> Dict[str, Any]:
        """Generate daily cash closing & payment reconciliation summary."""
        conn = get_conn()
        cur = conn.cursor()

        stats = cur.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN payment_method = 'Cash' THEN grand_total ELSE 0 END), 0) AS cash_sales,
                COALESCE(SUM(CASE WHEN payment_method = 'Card' THEN grand_total ELSE 0 END), 0) AS card_sales,
                COALESCE(SUM(CASE WHEN payment_method = 'UPI' THEN grand_total ELSE 0 END), 0) AS upi_sales,
                COALESCE(SUM(grand_total), 0) AS total_sales
            FROM sales_invoices
            WHERE DATE(created_at) = ? AND payment_status != 'Cancelled'
            """,
            (target_date,),
        ).fetchone()

        expenses = cur.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE expense_date = ?",
            (target_date,),
        ).fetchone()[0]

        opening_cash = 2000.0  # standard default opening register float
        cash_sales = round(stats["cash_sales"], 2)
        expected_cash = round(opening_cash + cash_sales - expenses, 2)

        existing = cur.execute(
            "SELECT * FROM daily_cash_closings WHERE closing_date = ?",
            (target_date,),
        ).fetchone()

        conn.close()

        return {
            "date": target_date,
            "opening_cash": opening_cash,
            "cash_sales": cash_sales,
            "card_sales": round(stats["card_sales"], 2),
            "upi_sales": round(stats["upi_sales"], 2),
            "total_sales": round(stats["total_sales"], 2),
            "expenses": round(expenses, 2),
            "expected_cash": expected_cash,
            "closed_record": dict(existing) if existing else None,
        }

    @staticmethod
    def record_daily_closing(
        target_date: str,
        actual_cash: float,
        cashier_name: str,
        verified_by: str,
        notes: str = "",
    ) -> Dict[str, Any]:
        summary = POSService.get_daily_closing_summary(target_date)
        expected = summary["expected_cash"]
        variance = round(actual_cash - expected, 2)

        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT OR REPLACE INTO daily_cash_closings(
                closing_date, store_id, cashier_name, opening_cash, cash_sales,
                card_sales, upi_sales, expenses, expected_cash, actual_cash,
                cash_variance, verified_by, notes
            ) VALUES(?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                target_date, cashier_name, summary["opening_cash"], summary["cash_sales"],
                summary["card_sales"], summary["upi_sales"], summary["expenses"],
                expected, actual_cash, variance, verified_by, notes,
            ),
        )
        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'CASH_CLOSING', 'Finance', ?)",
            (verified_by, f"Closed register for {target_date}: Expected ₹{expected:,.2f}, Actual ₹{actual_cash:,.2f}, Variance ₹{variance:,.2f}"),
        )
        conn.commit()
        conn.close()

        return {"success": True, "expected_cash": expected, "actual_cash": actual_cash, "variance": variance}

    @staticmethod
    def void_invoice(invoice_no: str, reason: str, approved_by: str = "Store Manager") -> Dict[str, Any]:
        """Poka-Yoke protected invoice cancellation / void bill with stock restoration and audit trail."""
        reason = (reason or "").strip()
        if not reason:
            return {"success": False, "error": "Poka-Yoke Alert: Mandatory approval reason required to void an invoice."}

        conn = get_conn()
        cur = conn.cursor()
        inv = cur.execute("SELECT * FROM sales_invoices WHERE invoice_no = ?", (invoice_no,)).fetchone()
        if not inv:
            conn.close()
            return {"success": False, "error": f"Invoice '{invoice_no}' not found."}
        if inv["payment_status"] == "Cancelled":
            conn.close()
            return {"success": False, "error": f"Poka-Yoke Alert: Invoice '{invoice_no}' is already cancelled."}

        items = cur.execute("SELECT product_id, quantity FROM sales_items WHERE invoice_id = ?", (inv["id"],)).fetchall()
        for itm in items:
            cur.execute("UPDATE products SET quantity = quantity + ? WHERE id = ?", (itm["quantity"], itm["product_id"]))
            cur.execute(
                "UPDATE store_inventory SET quantity = quantity + ? WHERE store_id = ? AND product_id = ?",
                (itm["quantity"], inv["store_id"], itm["product_id"]),
            )
            cur.execute(
                "INSERT INTO stock_movements(product_id, movement_type, quantity, note) VALUES(?, 'IN', ?, ?)",
                (itm["product_id"], itm["quantity"], f"Void Invoice {invoice_no} ({reason})"),
            )

        cur.execute("UPDATE sales_invoices SET payment_status = 'Cancelled' WHERE id = ?", (inv["id"],))
        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'VOID_INVOICE', 'Invoice', ?)",
            (approved_by, f"Cancelled bill {invoice_no} (₹{inv['grand_total']:,.2f}) - Reason: {reason}"),
        )
        conn.commit()
        conn.close()
        return {"success": True, "invoice_no": invoice_no}

    @staticmethod
    def create_promotion(
        coupon_code: str,
        title: str,
        discount_type: str,
        discount_value: float,
        min_purchase: float = 0.0,
        max_discount: float = 1000.0,
        usage_limit: int = 100,
        created_by: str = "Marketing Manager",
    ) -> Dict[str, Any]:
        """M07: Create a promotional coupon with Poka-Yoke duplicate and positive value validation."""
        code = (coupon_code or "").strip().upper()
        if not code or not title.strip():
            return {"success": False, "error": "Coupon code and title are required."}
        if discount_value <= 0 or usage_limit <= 0:
            return {"success": False, "error": "Discount value and usage limit must be greater than zero."}
        if discount_type == "Percentage" and discount_value > 90:
            return {"success": False, "error": "Poka-Yoke Alert: Percentage discount cannot exceed 90%."}

        conn = get_conn()
        cur = conn.cursor()
        exists = cur.execute("SELECT id FROM promotions WHERE coupon_code = ?", (code,)).fetchone()
        if exists:
            conn.close()
            return {"success": False, "error": f"Poka-Yoke Alert: Coupon code '{code}' already exists."}

        cur.execute(
            """
            INSERT INTO promotions(coupon_code, title, discount_type, discount_value, min_purchase, max_discount, usage_limit, is_active)
            VALUES(?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (code, title.strip(), discount_type, float(discount_value), float(min_purchase), float(max_discount), int(usage_limit)),
        )
        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'CREATE_PROMOTION', 'Marketing', ?)",
            (created_by, f"Created coupon {code} ({title.strip()}): {discount_value} ({discount_type})"),
        )
        conn.commit()
        conn.close()
        return {"success": True, "coupon_code": code}

    @staticmethod
    def toggle_promotion(promo_id: int, updated_by: str = "Marketing Manager") -> Dict[str, Any]:
        conn = get_conn()
        cur = conn.cursor()
        promo = cur.execute("SELECT coupon_code, is_active FROM promotions WHERE id = ?", (promo_id,)).fetchone()
        if not promo:
            conn.close()
            return {"success": False, "error": "Promotion not found."}
        new_state = 0 if promo["is_active"] else 1
        cur.execute("UPDATE promotions SET is_active = ? WHERE id = ?", (new_state, promo_id))
        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'TOGGLE_PROMOTION', 'Marketing', ?)",
            (updated_by, f"{'Activated' if new_state else 'Deactivated'} coupon {promo['coupon_code']}"),
        )
        conn.commit()
        conn.close()
        return {"success": True, "is_active": new_state}

    @staticmethod
    def create_customer(
        name: str,
        phone: str,
        email: str = "",
        membership_tier: str = "Bronze",
        created_by: str = "Cashier",
    ) -> Dict[str, Any]:
        """M07: Register customer profile with duplicate phone prevention (Poka-Yoke)."""
        name = (name or "").strip()
        phone = (phone or "").strip()
        if not name or not phone:
            return {"success": False, "error": "Customer name and phone number are required."}

        conn = get_conn()
        cur = conn.cursor()
        dup = cur.execute("SELECT id, name FROM customers WHERE phone = ?", (phone,)).fetchone()
        if dup:
            conn.close()
            return {"success": False, "error": f"Poka-Yoke Alert: Customer '{dup['name']}' is already registered with phone {phone}."}

        count = cur.execute("SELECT COUNT(*) FROM customers").fetchone()[0] + 1
        code = f"CUST-{count:03d}"
        while cur.execute("SELECT id FROM customers WHERE customer_code = ?", (code,)).fetchone():
            count += 1
            code = f"CUST-{count:03d}"

        cur.execute(
            """
            INSERT INTO customers(customer_code, name, phone, email, loyalty_points, membership_tier)
            VALUES(?, ?, ?, ?, 0, ?)
            """,
            (code, name, phone, (email or "").strip(), membership_tier),
        )
        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'REGISTER_CUSTOMER', 'Loyalty', ?)",
            (created_by, f"Registered customer {code} ({name} - {phone})"),
        )
        conn.commit()
        conn.close()
        return {"success": True, "customer_code": code}

    @staticmethod
    def get_expenses(limit: int = 30) -> List[Dict[str, Any]]:
        conn = get_conn()
        rows = conn.execute("SELECT * FROM expenses ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def record_expense(
        expense_date: str,
        category: str,
        amount: float,
        paid_to: str,
        payment_mode: str = "Cash",
        approved_by: str = "Accounts Staff",
        remarks: str = "",
    ) -> Dict[str, Any]:
        """M03: Record store expense for financial reconciliation."""
        if amount <= 0:
            return {"success": False, "error": "Expense amount must be greater than zero."}
        if not paid_to.strip():
            return {"success": False, "error": "Payee name is required."}

        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO expenses(expense_date, category, amount, paid_to, payment_mode, approved_by, remarks)
            VALUES(?, ?, ?, ?, ?, ?, ?)
            """,
            (expense_date, category, float(amount), paid_to.strip(), payment_mode, approved_by, remarks),
        )
        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'RECORD_EXPENSE', 'Finance', ?)",
            (approved_by, f"Logged {category} expense of ₹{amount:,.2f} paid to {paid_to.strip()}"),
        )
        conn.commit()
        conn.close()
        return {"success": True}
