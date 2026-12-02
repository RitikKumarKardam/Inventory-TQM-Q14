from database.db import get_conn
from utils.logger import log_audit


class ReportService:
    def __init__(self, username: str = "admin"):
        self.username = username

    def dashboard_metrics(self):
        conn = get_conn()
        metrics = {
            "total_products": conn.execute("SELECT COUNT(*) FROM products").fetchone()[0],
            "low_stock": conn.execute(
                "SELECT COUNT(*) FROM products WHERE quantity<=reorder_level"
            ).fetchone()[0],
            "total_suppliers": conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0],
            "stock_units": conn.execute(
                "SELECT COALESCE(SUM(quantity),0) FROM products"
            ).fetchone()[0],
        }
        conn.close()
        return metrics

    def low_stock_rows(self):
        conn = get_conn()
        rows = conn.execute(
            """
            SELECT sku,name,quantity,reorder_level
            FROM products
            WHERE quantity<=reorder_level
            ORDER BY quantity
            """
        ).fetchall()
        conn.close()
        return rows

    def quality_summary(self):
        conn = get_conn()
        summary = {
            "inventory_value": conn.execute(
                "SELECT COALESCE(SUM(quantity*price),0) FROM products"
            ).fetchone()[0],
            "audit_events": conn.execute(
                "SELECT COUNT(*) FROM audit_log"
            ).fetchone()[0],
            "error_events": conn.execute(
                "SELECT COUNT(*) FROM error_log"
            ).fetchone()[0],
            "low_stock": conn.execute(
                "SELECT COUNT(*) FROM products WHERE quantity<=reorder_level"
            ).fetchone()[0],
        }
        conn.close()
        return summary

    def recent_audit(self, limit: int = 8):
        conn = get_conn()
        rows = conn.execute(
            """
            SELECT username,action,entity,details,created_at
            FROM audit_log
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        conn.close()
        return rows

    def recent_errors(self, limit: int = 8):
        conn = get_conn()
        rows = conn.execute(
            """
            SELECT username,error_code,module,message,created_at
            FROM error_log
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        conn.close()
        return rows

    def category_distribution(self):
        conn = get_conn()
        rows = conn.execute(
            """
            SELECT COALESCE(c.name, 'Uncategorized') AS category,
                   COUNT(p.id) AS product_count,
                   COALESCE(SUM(p.quantity), 0) AS total_units,
                   COALESCE(SUM(p.quantity * p.price), 0.0) AS total_value
            FROM products p
            LEFT JOIN categories c ON c.id = p.category_id
            GROUP BY c.id
            ORDER BY total_value DESC
            """
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def movement_summary(self, limit: int = 10):
        conn = get_conn()
        rows = conn.execute(
            """
            SELECT m.id, m.movement_type, m.quantity, COALESCE(m.note, '') AS note,
                   m.created_at, p.sku, p.name AS product_name
            FROM stock_movements m
            JOIN products p ON p.id = m.product_id
            ORDER BY m.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # =========================================================================
    # M09 & M10 ANALYTICS: FAST/SLOW MOVING, BRANCH COMPARISON, EXCEPTIONS
    # =========================================================================
    def fast_slow_moving_products(self):
        """Classify products into Fast / Medium / Slow moving with reorder suggestion (FR-12)."""
        conn = get_conn()
        rows = conn.execute(
            """
            SELECT p.id, p.sku, p.name, p.quantity, p.reorder_level, p.price,
                   COALESCE(c.name, 'General') AS category,
                   COALESCE(SUM(CASE WHEN si.id IS NOT NULL AND s.payment_status != 'Cancelled' THEN si.quantity ELSE 0 END), 0) AS units_sold,
                   COALESCE(SUM(CASE WHEN si.id IS NOT NULL AND s.payment_status != 'Cancelled' THEN si.line_total ELSE 0 END), 0.0) AS sales_revenue
            FROM products p
            LEFT JOIN categories c ON p.category_id = c.id
            LEFT JOIN sales_items si ON si.product_id = p.id
            LEFT JOIN sales_invoices s ON si.invoice_id = s.id
            GROUP BY p.id
            ORDER BY units_sold DESC, p.quantity DESC
            """
        ).fetchall()
        conn.close()
        result = []
        for r in rows:
            d = dict(r)
            sold = d["units_sold"]
            if sold >= 5:
                d["velocity"] = "Fast-Moving"
                d["velocity_badge"] = "success"
            elif sold >= 1:
                d["velocity"] = "Moderate"
                d["velocity_badge"] = "info"
            else:
                d["velocity"] = "Slow / Non-Moving"
                d["velocity_badge"] = "warning"

            if d["quantity"] <= d["reorder_level"]:
                d["reorder_suggestion"] = f"Reorder +{max(10, d['reorder_level'] * 2 - d['quantity'])} units"
            elif sold >= 5 and d["quantity"] < d["reorder_level"] * 2:
                d["reorder_suggestion"] = "Plan Replenishment Soon"
            else:
                d["reorder_suggestion"] = "Healthy Stock"
            result.append(d)
        return result

    def branch_sales_comparison(self):
        """Branch / Store-wise sales and inventory comparison (FR-18)."""
        conn = get_conn()
        rows = conn.execute(
            """
            SELECT st.id, st.code, st.name, COALESCE(st.location, 'Campus') AS location,
                   COUNT(DISTINCT si.id) AS invoice_count,
                   COALESCE(SUM(CASE WHEN si.payment_status != 'Cancelled' THEN si.grand_total ELSE 0 END), 0.0) AS total_revenue,
                   COALESCE((SELECT SUM(sinv.quantity) FROM store_inventory sinv WHERE sinv.store_id = st.id), 0) AS store_units,
                   COALESCE((SELECT SUM(sinv.quantity * p.price) FROM store_inventory sinv JOIN products p ON p.id = sinv.product_id WHERE sinv.store_id = st.id), 0.0) AS stock_value
            FROM stores st
            LEFT JOIN sales_invoices si ON si.store_id = st.id
            GROUP BY st.id
            ORDER BY total_revenue DESC, st.id ASC
            """
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def financial_profit_summary(self):
        """Consolidated sales, tax, expenses & estimated gross margin report (FR-16, FR-18)."""
        conn = get_conn()
        sales = conn.execute(
            """
            SELECT COUNT(*) AS count,
                   COALESCE(SUM(subtotal), 0.0) AS subtotal,
                   COALESCE(SUM(discount_amount), 0.0) AS discounts,
                   COALESCE(SUM(tax_amount), 0.0) AS tax,
                   COALESCE(SUM(grand_total), 0.0) AS grand_total
            FROM sales_invoices
            WHERE payment_status != 'Cancelled'
            """
        ).fetchone()
        expenses = conn.execute("SELECT COALESCE(SUM(amount), 0.0) FROM expenses").fetchone()[0]
        refunds = conn.execute("SELECT COALESCE(SUM(refund_amount), 0.0) FROM returns_exchanges").fetchone()[0]
        conn.close()

        gross_sales = round(sales["grand_total"], 2)
        net_sales = round(sales["subtotal"] - sales["discounts"], 2)
        est_margin = round(net_sales * 0.24 - expenses, 2)  # 24% avg retail margin minus operating expenses
        return {
            "invoice_count": sales["count"],
            "gross_revenue": gross_sales,
            "net_taxable_sales": net_sales,
            "total_discounts": round(sales["discounts"], 2),
            "total_gst_collected": round(sales["tax"], 2),
            "total_expenses": round(expenses, 2),
            "total_refunds": round(refunds, 2),
            "estimated_net_profit": est_margin,
        }

    def void_and_exception_register(self):
        """Audit register of void/refunded invoices & physical audit variances (FR-17)."""
        conn = get_conn()
        void_bills = conn.execute(
            """
            SELECT invoice_no, cashier_name, grand_total, payment_method, payment_status, created_at
            FROM sales_invoices
            WHERE payment_status IN ('Cancelled', 'Refunded')
            ORDER BY id DESC
            LIMIT 20
            """
        ).fetchall()
        variances = conn.execute(
            """
            SELECT psc.audit_no, st.name AS store_name, p.sku, p.name AS product_name,
                   psc.system_quantity, psc.physical_quantity, psc.variance, psc.reason, psc.auditor, psc.created_at
            FROM physical_stock_counts psc
            JOIN stores st ON psc.store_id = st.id
            JOIN products p ON psc.product_id = p.id
            WHERE psc.variance != 0
            ORDER BY psc.id DESC
            LIMIT 20
            """
        ).fetchall()
        conn.close()
        return {
            "void_bills": [dict(r) for r in void_bills],
            "stock_variances": [dict(r) for r in variances],
        }

