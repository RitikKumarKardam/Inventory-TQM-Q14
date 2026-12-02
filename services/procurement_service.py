"""Procurement, Purchase Orders & Goods Receipt Note (GRN) Management Service (M05, M06)."""

from typing import Dict, List, Any, Optional
from database.db import get_conn


class ProcurementService:
    @staticmethod
    def get_purchase_orders() -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT po.*, s.name AS supplier_name, s.phone AS supplier_phone, s.email AS supplier_email,
                   COUNT(pi.id) AS item_count,
                   COALESCE(SUM(pi.quantity), 0) AS total_ordered_qty,
                   COALESCE(SUM(pi.received_quantity), 0) AS total_received_qty
            FROM purchase_orders po
            JOIN suppliers s ON po.supplier_id = s.id
            LEFT JOIN po_items pi ON po.id = pi.po_id
            GROUP BY po.id
            ORDER BY po.id DESC
            """
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def get_po_details(po_id: int) -> Optional[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        po = cur.execute(
            """
            SELECT po.*, s.name AS supplier_name, s.phone AS supplier_phone, s.email AS supplier_email
            FROM purchase_orders po
            JOIN suppliers s ON po.supplier_id = s.id
            WHERE po.id = ?
            """,
            (po_id,),
        ).fetchone()

        if not po:
            conn.close()
            return None

        items = cur.execute(
            """
            SELECT pi.*, p.name AS product_name, p.sku, p.price AS current_price
            FROM po_items pi
            JOIN products p ON pi.product_id = p.id
            WHERE pi.po_id = ?
            """,
            (po_id,),
        ).fetchall()
        conn.close()

        res = dict(po)
        res["items"] = [dict(i) for i in items]
        return res

    @staticmethod
    def create_purchase_order(
        supplier_id: int,
        items: List[Dict[str, Any]],
        created_by: str = "Purchase Manager",
        delivery_due: str = "",
    ) -> Dict[str, Any]:
        """Create new purchase order with line items."""
        if not items:
            return {"success": False, "error": "No items added to purchase order."}

        conn = get_conn()
        cur = conn.cursor()

        from datetime import datetime
        po_num = f"PO-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        total_amount = sum(float(i["quantity"]) * float(i["unit_price"]) for i in items)

        cur.execute(
            """
            INSERT INTO purchase_orders(po_number, supplier_id, total_amount, status, created_by, delivery_due)
            VALUES(?, ?, ?, 'Approved', ?, ?)
            """,
            (po_num, supplier_id, total_amount, created_by, delivery_due),
        )
        po_id = cur.lastrowid

        for itm in items:
            cur.execute(
                """
                INSERT INTO po_items(po_id, product_id, quantity, unit_price, received_quantity)
                VALUES(?, ?, ?, ?, 0)
                """,
                (po_id, itm["product_id"], itm["quantity"], itm["unit_price"]),
            )

        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'PO_CREATED', 'Procurement', ?)",
            (created_by, f"Created {po_num} for ₹{total_amount:,.2f} with {len(items)} line item(s)"),
        )

        conn.commit()
        conn.close()

        return {"success": True, "po_number": po_num, "po_id": po_id, "total_amount": total_amount}

    @staticmethod
    def update_po_status(po_id: int, status: str, updated_by: str = "Purchase Manager") -> Dict[str, Any]:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("UPDATE purchase_orders SET status = ?, approved_by = ? WHERE id = ?", (status, updated_by, po_id))
        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'PO_STATUS_UPDATE', 'Procurement', ?)",
            (updated_by, f"Updated PO ID {po_id} status to {status}"),
        )
        conn.commit()
        conn.close()
        return {"success": True, "status": status}

    @staticmethod
    def get_goods_receipt_notes() -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT g.*, s.name AS supplier_name, st.name AS store_name, po.po_number
            FROM goods_receipt_notes g
            JOIN suppliers s ON g.supplier_id = s.id
            LEFT JOIN stores st ON g.store_id = st.id
            LEFT JOIN purchase_orders po ON g.po_id = po.id
            ORDER BY g.id DESC
            """
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def record_grn(
        po_id: Optional[int],
        supplier_id: int,
        product_id: int,
        store_id: int,
        invoice_no: str,
        received_by: str,
        total_received: int,
        total_accepted: int,
        total_rejected: int,
        remarks: str = "",
    ) -> Dict[str, Any]:
        """Poka-Yoke protected Goods Receipt Note (GRN): Inwards stock ONLY for accepted goods."""
        if total_accepted + total_rejected != total_received:
            return {
                "success": False,
                "error": f"Poka-Yoke Alert: Accepted ({total_accepted}) + Rejected ({total_rejected}) must equal Total Received ({total_received}).",
            }

        conn = get_conn()
        cur = conn.cursor()

        from datetime import datetime
        grn_no = f"GRN-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        status = "PASSED" if total_rejected == 0 else ("PARTIAL" if total_accepted > 0 else "REJECTED")

        cur.execute(
            """
            INSERT INTO goods_receipt_notes(
                grn_number, po_id, supplier_id, store_id, invoice_no, received_by,
                inspection_status, total_received, total_accepted, total_rejected, remarks
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                grn_no, po_id, supplier_id, store_id, invoice_no, received_by,
                status, total_received, total_accepted, total_rejected, remarks,
            ),
        )

        # Update inventory ONLY for accepted items
        if total_accepted > 0 and product_id:
            cur.execute("UPDATE products SET quantity = quantity + ? WHERE id = ?", (total_accepted, product_id))
            cur.execute(
                """
                INSERT INTO store_inventory(store_id, product_id, quantity)
                VALUES(?, ?, ?)
                ON CONFLICT(store_id, product_id) DO UPDATE SET quantity = quantity + ?
                """,
                (store_id, product_id, total_accepted, total_accepted),
            )
            cur.execute(
                "INSERT INTO stock_movements(product_id, movement_type, quantity, note) VALUES(?, 'IN', ?, ?)",
                (product_id, total_accepted, f"GRN Inward {grn_no} (PO: {po_id or 'Direct'})"),
            )

        # Update PO item received quantity if linked
        if po_id and product_id:
            cur.execute(
                "UPDATE po_items SET received_quantity = received_quantity + ? WHERE po_id = ? AND product_id = ?",
                (total_accepted, po_id, product_id),
            )
            # Check if all PO items completed
            remaining = cur.execute(
                "SELECT SUM(quantity - received_quantity) FROM po_items WHERE po_id = ?",
                (po_id,),
            ).fetchone()[0] or 0
            if remaining <= 0:
                cur.execute("UPDATE purchase_orders SET status = 'Received' WHERE id = ?", (po_id,))

        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'GRN_RECORDED', 'Warehouse', ?)",
            (received_by, f"Recorded GRN {grn_no}: Received {total_received}, Accepted {total_accepted}, Rejected {total_rejected}"),
        )

        conn.commit()
        conn.close()

        return {
            "success": True,
            "grn_number": grn_no,
            "accepted_qty": total_accepted,
            "rejected_qty": total_rejected,
            "status": status,
        }
