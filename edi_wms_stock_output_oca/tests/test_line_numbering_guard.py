# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import fields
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
                            "name": self.product.name,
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

    def test_exported_picking_does_not_auto_renumber(self):
        """The lines of an exported transfer are not renumbered anymore."""
        picking = self._create_picking()
        picking.edi_exported_on = fields.Datetime.now()
        self.assertFalse(picking._line_renumber_needed())
