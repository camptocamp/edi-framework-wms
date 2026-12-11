# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo.fields import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "edi")
class TestLineNumberingWmsExportedGuard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.product = cls.env["product.product"].search(
            [("is_storable", "=", True)], limit=1
        )
        if not cls.product:
            cls.product = (
                cls.env["product.template"]
                .create(
                    {
                        "name": "Widget",
                        "default_code": "WID-LINE-NUMBERING-GUARD",
                        "type": "consu",
                        "is_storable": True,
                    }
                )
                .product_variant_id
            )

    def _create_picking(self):
        picking_type = self.warehouse.in_type_id
        return self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 10,
                            "product_uom": self.product.uom_id.id,
                            "location_id": picking_type.default_location_src_id.id,
                            "location_dest_id": (
                                picking_type.default_location_dest_id.id
                            ),
                        },
                    )
                ],
            }
        )

    def test_wms_exported_picking_does_not_auto_renumber(self):
        picking = self._create_picking()
        picking.wms_exported = True
        self.assertFalse(picking._line_renumber_needed())

    def test_wms_exported_batch_does_not_auto_renumber(self):
        picking = self._create_picking()
        batch = self.env["stock.picking.batch"].create(
            {
                "picking_type_id": self.warehouse.in_type_id.id,
                "picking_ids": [Command.set(picking.ids)],
            }
        )
        batch.wms_exported = True
        self.assertFalse(batch._line_renumber_needed())
