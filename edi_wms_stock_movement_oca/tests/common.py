# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import json
from unittest.mock import Mock

from odoo.tests import tagged
from odoo.tests.common import RecordCapturer, TransactionCase

from odoo.addons.base.tests.common import DISABLED_MAIL_CONTEXT

CONTENT_LOGGER = (
    "odoo.addons.edi_wms_stock_movement_oca.models.edi_wms_stock_move_content"
)


# After every module is loaded: the tests create records of models that other
# installed modules extend (e.g. required columns on partners), and project
# modules override this module's hooks.
@tagged("edi", "post_install", "-at_install")
class StockMovementTestCommon(TransactionCase):
    """Test base: a test WMS backend, products, and WMS stock movement messages."""

    @classmethod
    def setUpClass(cls):
        """Set up the WMS backend, the exchange type, a partner and the products."""
        super().setUpClass()
        cls.env = cls.env(
            context=dict(
                cls.env.context,
                # Avoid the cron-less "quick exec" path firing the
                # generate handler (and any side-effects like webservice
                # sending) during the test, unless a specific test
                # opts back in.
                edi__skip_quick_exec=True,
                **DISABLED_MAIL_CONTEXT,
            )
        )
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls._setup_wms_backend()
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Supplier",
                "street": "Main 1",
                "zip": "1000",
                "city": "City",
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Widget",
                "default_code": "WID-1",
                "type": "consu",
                "is_storable": True,
                "list_price": 10.0,
            }
        )
        cls.product_2 = cls.env["product.product"].create(
            {
                "name": "Widget 2",
                "default_code": "WID-2",
                "type": "consu",
                "is_storable": True,
                "list_price": 10.0,
            }
        )
        cls.product_lot = cls.env["product.product"].create(
            {
                "name": "Widget lot",
                "default_code": "WIDLOT-1",
                "type": "consu",
                "tracking": "lot",
                "is_storable": True,
                "list_price": 10.0,
            }
        )
        cls.product_lot_2 = cls.env["product.product"].create(
            {
                "name": "Widget lot 2",
                "default_code": "WIDLOT-2",
                "type": "consu",
                "tracking": "lot",
                "is_storable": True,
                "list_price": 10.0,
            }
        )

    @classmethod
    def _setup_wms_backend(cls):
        """Exchange the stock movements with a test WMS backend."""
        cls.backend_type = cls.env["edi.backend.type"].create(
            {
                "name": "Test WMS",
                "code": "test_edi_wms_stock_movement_oca",
                "wms": True,
            }
        )
        cls.backend = cls.env["edi.backend"].create(
            {
                "name": "Test WMS",
                "backend_type_id": cls.backend_type.id,
                "warehouse_id": cls.warehouse.id,
            }
        )
        cls.exchange_type_stock_movement = cls.env["edi.exchange.type"].create(
            {
                "name": "Test WMS stock movement",
                "code": "test_edi_wms_stock_movement_oca.stock_movement",
                "direction": "input",
                "backend_type_id": cls.backend_type.id,
                "backend_id": cls.backend.id,
                "exchange_file_ext": "json",
                "process_model_id": cls.env["ir.model"]
                .search([("is_edi_processor", "=", True)], limit=1)
                .id,
            }
        )

    def _split_incoming_message(self, exchange_record):
        """Store each item of a stock movement message as a movement content.

        This is what the processor of a WMS integration does.
        """
        items = json.loads(exchange_record._get_file_content())
        return self.env["edi.wms.stock.move.content"].create(
            [
                {"exchange_record_id": exchange_record.id, "content": item}
                for item in items
            ]
        )

    def setUp(self):
        """Silence the progress commit of the cron, which tests forbid."""
        super().setUp()
        # Outside of a cron run, the progress is committed, which tests forbid
        self.commit_progress = Mock(return_value=1.0)
        self.patch(self.registry["ir.cron"], "_commit_progress", self.commit_progress)

    @classmethod
    def _create_incoming_message(cls, json_payload):
        """Create the exchange record of a stock movement message with the payload."""
        record = cls.backend.create_record(
            cls.exchange_type_stock_movement.code,
            {"edi_exchange_state": "input_received"},
        )
        record._set_file_content(json.dumps(json_payload))
        return record

    def _process_incoming_messages(self, *json_payloads):
        """Receive one WMS stock movement message per payload.

        :return: the movement contents the messages were split into.
        """
        with RecordCapturer(self.env["edi.wms.stock.move.content"]) as rc:
            for json_payload in json_payloads:
                self._split_incoming_message(
                    self._create_incoming_message(json_payload)
                )
        return rc.records

    @classmethod
    def _update_quantity(cls, product, quantity, lot=None):
        """Put the quantity of the product in stock."""
        cls.env["stock.quant"]._update_available_quantity(
            product, cls.stock_location, quantity, lot_id=lot
        )
        product._compute_quantities()
