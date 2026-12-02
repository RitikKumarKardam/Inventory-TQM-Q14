"""Multi-Store Warehouse, Stock Transfer & Physical Audit Management Service (M05, M10)."""

from typing import Dict, List, Any, Optional
from database.db import get_conn


class WarehouseService:
    @staticmethod
    def get_stores() -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        rows = cur.execute("SELECT * FROM stores ORDER BY id ASC").fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def get_store_inventory(store_id: Optional[int] = None) -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        query = """
            SELECT si.id, si.store_id, si.product_id, si.quantity, si.updated_at,
                   s.name AS store_name, s.code AS store_code,
                   p.sku, p.name AS product_name, p.price, p.reorder_level,
                   COALESCE(c.name, 'General') AS category_name,
                   COALESCE(p.brand, 'Generic') AS brand
            FROM store_inventory si
            JOIN stores s ON si.store_id = s.id
            JOIN products p ON si.product_id = p.id
            LEFT JOIN categories c ON p.category_id = c.id
        """
        params = ()
        if store_id:
            query += " WHERE si.store_id = ?"
            params = (store_id,)
        query += " ORDER BY s.id ASC, p.name ASC"

        rows = cur.execute(query, params).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def get_stock_transfers() -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT st.*, s1.name AS from_store_name, s2.name AS to_store_name,
                   p.name AS product_name, p.sku
            FROM stock_transfers st
            JOIN stores s1 ON st.from_store_id = s1.id
            JOIN stores s2 ON st.to_store_id = s2.id
            JOIN products p ON st.product_id = p.id
            ORDER BY st.id DESC
            """
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def create_stock_transfer(
        from_store_id: int,
        to_store_id: int,
        product_id: int,
        quantity: int,
        requested_by: str = "Storekeeper",
        notes: str = "",
    ) -> Dict[str, Any]:
        """Poka-Yoke protected inter-store transfer creation."""
        if from_store_id == to_store_id:
            return {"success": False, "error": "Poka-Yoke Alert: Source and Destination stores cannot be the same."}

        if quantity <= 0:
            return {"success": False, "error": "Transfer quantity must be greater than zero."}

        conn = get_conn()
        cur = conn.cursor()

        # Check source inventory
        src_inv = cur.execute(
            "SELECT quantity FROM store_inventory WHERE store_id = ? AND product_id = ?",
            (from_store_id, product_id),
        ).fetchone()

        avail = src_inv["quantity"] if src_inv else 0
        if avail < quantity:
            conn.close()
            return {
                "success": False,
                "error": f"Poka-Yoke Alert: Insufficient stock at source store. Available: {avail}, Requested: {quantity}.",
            }

        from datetime import datetime
        trf_no = f"TRF-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        cur.execute(
            """
            INSERT INTO stock_transfers(
                transfer_no, from_store_id, to_store_id, product_id, quantity,
                status, requested_by, notes
            ) VALUES(?, ?, ?, ?, ?, 'Pending', ?, ?)
            """,
            (trf_no, from_store_id, to_store_id, product_id, quantity, requested_by, notes),
        )

        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'TRANSFER_REQUEST', 'Warehouse', ?)",
            (requested_by, f"Created {trf_no}: Transfer {quantity} units from Store {from_store_id} to {to_store_id}"),
        )

        conn.commit()
        conn.close()
        return {"success": True, "transfer_no": trf_no}

    @staticmethod
    def update_transfer_status(
        transfer_id: int,
        action: str,  # 'approve', 'dispatch', 'receive', 'cancel'
        updated_by: str = "Store Manager",
    ) -> Dict[str, Any]:
        """Manage transfer lifecycle: Pending -> Approved -> Dispatched -> Received."""
        conn = get_conn()
        cur = conn.cursor()

        trf = cur.execute("SELECT * FROM stock_transfers WHERE id = ?", (transfer_id,)).fetchone()
        if not trf:
            conn.close()
            return {"success": False, "error": "Transfer record not found."}

        cur_status = trf["status"]
        new_status = cur_status

        if action == "approve" and cur_status == "Pending":
            new_status = "Approved"
        elif action == "dispatch" and cur_status in ("Pending", "Approved"):
            # Deduct from source store inventory
            cur.execute(
                "UPDATE store_inventory SET quantity = quantity - ? WHERE store_id = ? AND product_id = ?",
                (trf["quantity"], trf["from_store_id"], trf["product_id"]),
            )
            new_status = "Dispatched"
        elif action == "receive" and cur_status == "Dispatched":
            # Add to destination store inventory
            cur.execute(
                """
                INSERT INTO store_inventory(store_id, product_id, quantity)
                VALUES(?, ?, ?)
                ON CONFLICT(store_id, product_id) DO UPDATE SET quantity = quantity + ?
                """,
                (trf["to_store_id"], trf["product_id"], trf["quantity"], trf["quantity"]),
            )
            new_status = "Received"
        elif action == "cancel":
            if cur_status == "Dispatched":
                # Restore source store
                cur.execute(
                    "UPDATE store_inventory SET quantity = quantity + ? WHERE store_id = ? AND product_id = ?",
                    (trf["quantity"], trf["from_store_id"], trf["product_id"]),
                )
            new_status = "Cancelled"
        else:
            conn.close()
            return {"success": False, "error": f"Invalid transition from '{cur_status}' via '{action}'."}

        cur.execute(
            "UPDATE stock_transfers SET status = ?, approved_by = ? WHERE id = ?",
            (new_status, updated_by, transfer_id),
        )

        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'TRANSFER_STATUS', 'Warehouse', ?)",
            (updated_by, f"Updated transfer {trf['transfer_no']} to {new_status}"),
        )

        conn.commit()
        conn.close()
        return {"success": True, "status": new_status}

    @staticmethod
    def get_physical_audits() -> List[Dict[str, Any]]:
        conn = get_conn()
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT psc.*, s.name AS store_name, p.name AS product_name, p.sku
            FROM physical_stock_counts psc
            JOIN stores s ON psc.store_id = s.id
            JOIN products p ON psc.product_id = p.id
            ORDER BY psc.id DESC
            """
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def record_physical_audit(
        store_id: int,
        product_id: int,
        physical_quantity: int,
        reason: str,
        auditor: str = "Quality Auditor",
    ) -> Dict[str, Any]:
        """Poka-Yoke protected physical count audit with automatic variance calculation."""
        conn = get_conn()
        cur = conn.cursor()

        # Get system quantity for store
        inv = cur.execute(
            "SELECT quantity FROM store_inventory WHERE store_id = ? AND product_id = ?",
            (store_id, product_id),
        ).fetchone()

        system_qty = inv["quantity"] if inv else 0
        variance = physical_quantity - system_qty

        from datetime import datetime
        audit_no = f"AUD-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        cur.execute(
            """
            INSERT INTO physical_stock_counts(
                audit_no, store_id, product_id, system_quantity, physical_quantity,
                variance, reason, auditor, status
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, 'Approved')
            """,
            (audit_no, store_id, product_id, system_qty, physical_quantity, variance, reason, auditor),
        )

        # If variance exists, adjust system stock to match physical reality
        if variance != 0:
            cur.execute(
                """
                INSERT INTO store_inventory(store_id, product_id, quantity)
                VALUES(?, ?, ?)
                ON CONFLICT(store_id, product_id) DO UPDATE SET quantity = ?
                """,
                (store_id, product_id, physical_quantity, physical_quantity),
            )
            cur.execute(
                "UPDATE products SET quantity = quantity + ? WHERE id = ?",
                (variance, product_id),
            )
            cur.execute(
                "INSERT INTO stock_movements(product_id, movement_type, quantity, note) VALUES(?, ?, ?, ?)",
                (
                    product_id,
                    "IN" if variance > 0 else "OUT",
                    abs(variance),
                    f"Physical Stock Audit {audit_no} Variance Adjustment: {variance:+d}",
                ),
            )

        cur.execute(
            "INSERT INTO audit_log(username, action, entity, details) VALUES(?, 'PHYSICAL_AUDIT', 'Quality', ?)",
            (auditor, f"Audit {audit_no}: Sys {system_qty}, Phys {physical_quantity}, Var {variance:+d}"),
        )

        conn.commit()
        conn.close()

        return {"success": True, "audit_no": audit_no, "system_qty": system_qty, "physical_qty": physical_quantity, "variance": variance}
