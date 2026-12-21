# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import re
from unittest import mock

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestStockPickingTypeExchangeType(TransactionCase):
    """The WMS exchange type of an export comes from the operation type."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.picking_type_model = cls.env["stock.picking.type"].with_context(
            active_test=False
        )
        wms_backend_type = cls.env["edi.backend.type"].create(
            {"name": "Test WMS", "code": "test_edi_wms_stock_output_oca", "wms": True}
        )
        backend = cls.env["edi.backend"].create(
            {
                "name": "Test WMS",
                "backend_type_id": wms_backend_type.id,
                "warehouse_id": cls.env.ref("stock.warehouse0").id,
            }
        )
        sender_model = cls.env["ir.model"].search(
            [("is_edi_sender", "=", True)], limit=1
        )
        cls.exchange_type, cls.other_exchange_type = cls.env[
            "edi.exchange.type"
        ].create(
            [
                {
                    "name": name,
                    "code": code,
                    "backend_id": backend.id,
                    "backend_type_id": backend.backend_type_id.id,
                    "direction": "output",
                    "send_model_id": sender_model.id,
                }
                for name, code in (
                    ("Test WMS export", "test_wms_picking_type_export"),
                    ("Test other WMS export", "test_wms_picking_type_other_export"),
                )
            ]
        )
        cls.warehouse = backend.warehouse_id
        cls.other_warehouse = cls.env["stock.warehouse"].create(
            {"name": "WMS Test Other Warehouse", "code": "WTO"}
        )

    def _make_picking(self, picking_type, **values):
        """Return a new transfer of `picking_type`."""
        return self.env["stock.picking"].create(
            {"picking_type_id": picking_type.id, **values}
        )

    def test_export_types(self):
        """Only the operation types of the code with an exchange type are used."""
        self.warehouse.in_type_id.edi_wms_exchange_type_id = self.exchange_type
        self.warehouse.out_type_id.edi_wms_exchange_type_id = self.exchange_type
        self.assertEqual(
            self.picking_type_model._edi_wms_export_types("incoming"),
            self.warehouse.in_type_id,
        )

    def test_action_export_uses_operation_type(self):
        """The manual export uses the exchange type of each operation type.

        Scenario:
            1. Two operation types with different exchange types.
            2. Export a transfer of each.
        Expected:
            - Each transfer is exported with its operation type's exchange type.
        """
        in_type = self.warehouse.in_type_id
        out_type = self.other_warehouse.out_type_id
        in_type.edi_wms_exchange_type_id = self.exchange_type
        out_type.edi_wms_exchange_type_id = self.other_exchange_type
        pickings = self._make_picking(in_type) | self._make_picking(out_type)
        with mock.patch.object(
            type(pickings), "_edi_wms_export", autospec=True
        ) as export:
            pickings.action_edi_wms_export()
        self.assertEqual(
            {(call.args[0], call.args[1]) for call in export.call_args_list},
            {
                (pickings[0], self.exchange_type),
                (pickings[1], self.other_exchange_type),
            },
        )

    def test_action_export_type_not_set_up(self):
        """Exporting a transfer of an operation type not set up is refused."""
        picking = self._make_picking(self.warehouse.int_type_id)
        message = (
            f"Operation type {self.warehouse.int_type_id.display_name} is not set "
            "up for WMS export."
        )
        with self.assertRaisesRegex(UserError, f"^{re.escape(message)}$"):
            picking.action_edi_wms_export()
