# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import EdiWmsStockCommon


@tagged("post_install", "-at_install", "edi")
class TestEdiWmsExportConsumerMixinPreExportHook(EdiWmsStockCommon):
    """`_edi_wms_pre_export_hook` must only gate WMS exports.

    Other modules (e.g. a despatch advice integration) create exchange records
    for `stock.picking` on a different backend, often *after* the picking
    is 'done' (e.g. to send a despatch advice once a delivery is
    validated). The generic `_edi_create_exchange_record` override must
    not apply the WMS-only "waiting/ready" business rule to those.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        other_backend_type = cls.env["edi.backend.type"].create(
            {"name": "Test Other Backend Type", "code": "test_other_backend"}
        )
        cls.other_backend = cls.env["edi.backend"].create(
            {"name": "Test Other Backend", "backend_type_id": other_backend_type.id}
        )
        cls.other_exchange_type = cls.env["edi.exchange.type"].create(
            {
                "name": "Test other export",
                "code": "test_stock_common_other_export",
                "backend_id": cls.other_backend.id,
                "backend_type_id": other_backend_type.id,
                "direction": "output",
                "send_model_id": cls.sender_model.id,
            }
        )
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()
        cls.picking.move_ids.quantity = 10
        cls.picking.button_validate()
        assert cls.picking.state == "done"

    def test_non_wms_export_on_done_picking_is_not_blocked(self):
        """An exchange of a non WMS backend is not refused on a done transfer.

        Simulates a despatch advice integration sending a despatch advice for
        a transfer that just turned done.
        """
        exchange_record = self.picking._edi_create_exchange_record(
            self.other_exchange_type
        )
        self.assertEqual(exchange_record.type_id, self.other_exchange_type)

    def test_wms_export_on_done_picking_is_still_blocked(self):
        """An export to a WMS backend is refused on a done transfer."""
        with self.assertRaisesRegex(
            UserError, "^Only waiting and ready pickings can be exported to WMS$"
        ):
            self.picking._edi_create_exchange_record(self.exchange_type)

    def test_backend_and_vals_are_passed_on(self):
        """The backend and the values given are used to create the record.

        Expected:
            - An exchange type without backend is exported on the given
              backend, with the extra values.
        """
        exchange_type = self.other_exchange_type.copy(
            {"code": "test_stock_common_no_backend", "backend_id": False}
        )
        exchange_record = self.picking._edi_create_exchange_record(
            exchange_type,
            backend=self.other_backend,
            vals={"edi_exchange_state": "new"},
        )
        self.assertEqual(exchange_record.backend_id, self.other_backend)
