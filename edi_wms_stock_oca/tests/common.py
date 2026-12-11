# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.fields import Command
from odoo.tests.common import TransactionCase


class EdiWmsStockCommon(TransactionCase):
    """Test backend, exchange type and transfers shared by the tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.sender_model = cls.env["ir.model"].search(
            [("is_edi_sender", "=", True)], limit=1
        )
        cls.backend_type = cls.env["edi.backend.type"].create(
            {"name": "Test WMS", "code": "test_edi_wms_stock_oca", "wms": True}
        )
        cls.backend = cls.env["edi.backend"].create(
            {
                "name": "Test WMS",
                "backend_type_id": cls.backend_type.id,
                "warehouse_id": cls.warehouse.id,
            }
        )
        cls.exchange_type = cls.env["edi.exchange.type"].create(
            {
                "name": "Test WMS export",
                "code": "test_edi_wms_stock_oca_export",
                "backend_id": cls.backend.id,
                "backend_type_id": cls.backend_type.id,
                "direction": "output",
                "send_model_id": cls.sender_model.id,
                "lock_record_on_send": True,
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Test WMS product",
                "default_code": "TEST-WMS-STOCK",
                "type": "consu",
                "is_storable": True,
            }
        )

    @classmethod
    def _create_picking(cls, picking_type=None, qty=10, **values):
        """Return a new transfer of `picking_type` (receipts by default)."""
        picking_type = picking_type or cls.warehouse.in_type_id
        return cls.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": qty,
                            "product_uom": cls.product.uom_id.id,
                            "location_id": picking_type.default_location_src_id.id,
                            "location_dest_id": (
                                picking_type.default_location_dest_id.id
                            ),
                        }
                    )
                ],
                **values,
            }
        )

    @classmethod
    def _create_batch(cls, pickings, picking_type=None):
        """Return a new in progress batch of `pickings`."""
        batch = cls.env["stock.picking.batch"].create(
            {
                "picking_type_id": (picking_type or pickings.picking_type_id[:1]).id,
                "picking_ids": [Command.set(pickings.ids)],
            }
        )
        batch.action_confirm()
        return batch
