# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import functools
import json
from unittest import SkipTest
from unittest.mock import Mock

from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import RecordCapturer, TransactionCase

from odoo.addons.base.tests.common import DISABLED_MAIL_CONTEXT

CONTENT_LOGGER = (
    "odoo.addons.edi_wms_stock_reception_oca.models.edi_wms_stock_move_content"
)


# After every module is loaded: the tests create records of models that other
# installed modules extend (e.g. required columns on partners), and project
# modules override this module's hooks.
@tagged("edi", "post_install", "-at_install")
class StockReceptionTestCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        """Set up the WMS backend, the exchange types and the stock to receive."""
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
        cls._setup_wms_exchange_types()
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
        cls.product_expiry = cls.env["product.product"].create(
            {
                "name": "Widget expiry",
                "default_code": "WIDEXP-1",
                "type": "consu",
                "tracking": "lot",
                "use_expiration_date": True,
                "expiration_time": 365,
                "use_time": 90,
                "is_storable": True,
                "list_price": 10.0,
            }
        )

    @classmethod
    def _setup_wms_exchange_types(cls):
        """Exchange the receptions with a test WMS backend.

        The incoming operation types of the warehouse are exported with the
        test exchange type, whatever WMS integration is installed.
        """
        backend_type = cls.env["edi.backend.type"].create(
            {
                "name": "Test WMS",
                "code": "test_edi_wms_stock_reception_oca",
                "wms": True,
            }
        )
        cls.backend = cls.env["edi.backend"].create(
            {
                "name": "Test WMS",
                "backend_type_id": backend_type.id,
                "warehouse_id": cls.warehouse.id,
            }
        )
        cls.exchange_type_reception_create = cls.env["edi.exchange.type"].create(
            {
                "name": "Test WMS reception",
                "code": "test_edi_wms_stock_reception_oca.reception_create",
                "direction": "output",
                "backend_type_id": backend_type.id,
                "backend_id": cls.backend.id,
                "exchange_file_ext": "json",
                "send_model_id": cls.env["ir.model"]
                .search([("is_edi_sender", "=", True)], limit=1)
                .id,
            }
        )
        cls.exchange_type_stock_movement = cls.env["edi.exchange.type"].create(
            {
                "name": "Test WMS stock movement",
                "code": "test_edi_wms_stock_reception_oca.stock_movement",
                "direction": "input",
                "backend_type_id": backend_type.id,
                "backend_id": cls.backend.id,
                "exchange_file_ext": "json",
                "process_model_id": cls.env["ir.model"]
                .search([("is_edi_processor", "=", True)], limit=1)
                .id,
            }
        )
        cls.env["stock.picking.type"].with_context(active_test=False).search(
            [("warehouse_id", "=", cls.warehouse.id), ("code", "=", "incoming")]
        ).edi_wms_exchange_type_id = cls.exchange_type_reception_create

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

    def _outbound_records_for(self, picking):
        """Return the reception export records created for the picking or batch."""
        return self.env["edi.exchange.record"].search(
            [
                ("model", "=", picking._name),
                ("res_id", "=", picking.id),
                ("type_id", "=", self.exchange_type_reception_create.id),
            ]
        )

    @classmethod
    def _create_incoming_message(cls, json_payload):
        """Create the exchange record of a stock movement message with the payload."""
        record = cls.backend.create_record(
            cls.exchange_type_stock_movement.code,
            {"edi_exchange_state": "input_received"},
        )
        record._set_file_content(json.dumps(json_payload))
        return record

    @classmethod
    def _reception_json(cls, move, quantity, reference=None, **values):
        """Build the WMS payload of a free stock reception on ``move``.

        :param reference: the reference reported by the WMS, defaults to the
            move's picking.
        :param values: payload values to add or override.
        """
        return {
            "movement_type": "reception",
            "reference": reference or move.picking_id.name,
            "position": move.position,
            "product": move.product_id.default_code,
            "quantity": quantity,
            "stock_type": "free",
            **values,
        }

    @classmethod
    def _cancelation_json(cls, move, reference=None, **values):
        """Build the WMS payload cancelling what is still open on ``move``.

        :param reference: the reference reported by the WMS, defaults to the
            move's picking.
        :param values: payload values to add or override.
        """
        return {
            "movement_type": "cancelation",
            "reference": reference or move.picking_id.name,
            "position": move.position,
            "product": move.product_id.default_code,
            "quantity": 0,
            **values,
        }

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
    def _make_purchase_order(cls, lines_spec, **values):
        """Create and confirm a purchase order from ``(product, quantity)`` lines."""
        purchase_values = {
            "partner_id": cls.partner.id,
            "order_line": [
                Command.create(
                    {
                        "product_id": line_spec[0].id,
                        "product_qty": line_spec[1],
                        "product_uom_id": line_spec[0].uom_id.id,
                        "price_unit": line_spec[0].list_price,
                    }
                )
                for line_spec in lines_spec
            ],
        }
        purchase_values.update(values)
        return cls.env["purchase.order"].create(purchase_values)

    @classmethod
    def _make_incoming_picking(
        cls, lines_spec, with_purchase_order=True, **purchase_values
    ):
        """Build an incoming receipt picking for the given product lines.

        :param lines_spec: list of ``(product, quantity)`` tuples.
        :param with_purchase_order: when ``True`` (default), the picking is
            generated by confirming a purchase order, so its moves carry a
            ``purchase_line_id``. When ``False``, the ``stock.picking`` and
            its moves are created directly (manual receipt / receipt after a
            manufacturing order), so the moves carry no ``purchase_line_id``.
            ``base_line_numbering``'s ``line.numbering.mixin`` create/write
            hooks assign ``position`` on the picking's moves on creation
            either way, keeping ``position`` matching deterministic.
        """
        if with_purchase_order:
            purchase_order = cls._make_purchase_order(
                lines_spec,
                **purchase_values,
            )
            purchase_order.button_confirm()
            return purchase_order.picking_ids

        picking_type = cls.warehouse.in_type_id
        supplier_location = cls.env.ref("stock.stock_location_suppliers")
        picking = cls.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": supplier_location.id,
                "location_dest_id": cls.stock_location.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": line_spec[0].id,
                            "product_uom_qty": line_spec[1],
                            "product_uom": line_spec[0].uom_id.id,
                            "location_id": supplier_location.id,
                            "location_dest_id": cls.stock_location.id,
                        }
                    )
                    for line_spec in lines_spec
                ],
            }
        )
        picking.action_confirm()
        return picking

    @classmethod
    def _make_outgoing_picking(cls, lines_spec):
        """Create a reserved delivery from ``(product, quantity)`` lines."""
        picking = cls.env["stock.picking"].create(
            {
                "partner_id": cls.partner.id,
                "picking_type_id": cls.warehouse.out_type_id.id,
                "location_id": cls.stock_location.id,
                "location_dest_id": cls.partner.property_stock_customer.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": line_spec[0].id,
                            "product_uom_qty": line_spec[1],
                            "product_uom": line_spec[0].uom_id.id,
                            "location_id": cls.stock_location.id,
                            "location_dest_id": (
                                cls.partner.property_stock_customer.id
                            ),
                        }
                    )
                    for line_spec in lines_spec
                ],
            }
        )
        picking.action_confirm()
        return picking

    @classmethod
    def _update_quantity(cls, product, quantity, lot=None):
        """Put the quantity of the product in stock."""
        cls.env["stock.quant"]._update_available_quantity(
            product, cls.stock_location, quantity, lot_id=lot
        )
        product._compute_quantities()


def skip_without_batch_lock(func):
    """Skip the test when `edi_wms_stock_lock_batch_output_oca` is not installed."""

    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        """Run the test only if the lock of the batches is installed."""
        module = "edi_wms_stock_lock_batch_output_oca"
        if not self.env["ir.module.module"].search_count(
            [("name", "=", module), ("state", "=", "installed")]
        ):
            self.skipTest(f"{module} is not installed")
        return func(self, *args, **kwargs)

    return wrapper


class StockReceptionLockTestCommon(StockReceptionTestCommon):
    """Receipts sent to the WMS, with the lock of the sent records active.

    The tests are skipped when `edi_wms_stock_lock_output_oca` is not installed.
    Those about the batches need `edi_wms_stock_lock_batch_output_oca` too.
    """

    @classmethod
    def setUpClass(cls):
        """Skip the tests when the lock of the sent records is not installed."""
        super().setUpClass()
        lock_module = cls.env["ir.module.module"].search(
            [
                ("name", "=", "edi_wms_stock_lock_output_oca"),
                ("state", "=", "installed"),
            ]
        )
        if not lock_module:
            raise SkipTest("edi_wms_stock_lock_output_oca is not installed")
        cls.exchange_type_reception_create.lock_record_on_send = True

    def _lock(self, record):
        """Flag `record` as exported and create its exchange, already sent."""
        record.wms_exported = True
        self.backend.create_record(
            self.exchange_type_reception_create.code,
            {
                "model": record._name,
                "res_id": record.id,
                "edi_exchange_state": "output_sent",
            },
        )
