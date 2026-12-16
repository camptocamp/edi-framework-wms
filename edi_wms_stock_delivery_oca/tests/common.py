# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import functools
import json
from unittest import SkipTest

from odoo.orm.commands import Command
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.base.tests.common import DISABLED_MAIL_CONTEXT


# After every module is loaded: the tests create records of models that other
# installed modules extend (e.g. required columns on partners), and project
# modules override this module's hooks.
@tagged("edi", "post_install", "-at_install")
class StockDeliveryTestCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        """Set up the WMS backend, the exchange types and the stock to deliver."""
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
        # Partners and product for purchases and sales
        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Customer",
                "street": "Avenue du Port 2",
                "street2": "Street2",
                "phone": "+41 22 000 00 00",
                "zip": "1200",
                "city": "Genève",
                "country_id": cls.env.ref("base.ch").id,
            }
        )
        cls.supplier = cls.env["res.partner"].create(
            {
                "name": "Supplier",
                "street": "Avenue du Port 1",
                "zip": "1200",
                "city": "Genève",
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Widget",
                "default_code": "WID-1",
                "type": "consu",
                "is_storable": True,
                "list_price": 10.0,
                "seller_ids": [Command.create({"partner_id": cls.supplier.id})],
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
        # Cancel pre existing batches
        cls.env["stock.picking"].search(
            [
                ("picking_type_code", "=", "outgoing"),
                ("state", "not in", ("cancel", "done")),
            ]
        ).action_cancel()
        cls.env["stock.picking.batch"].search([]).action_cancel()

    @classmethod
    def _setup_wms_exchange_types(cls):
        """Exchange the deliveries with a test WMS backend.

        The outgoing operation types of the warehouse are exported with the
        test exchange type, whatever WMS integration is installed.
        """
        backend_type = cls.env["edi.backend.type"].create(
            {"name": "Test WMS", "code": "test_edi_wms_stock_delivery_oca", "wms": True}
        )
        cls.backend = cls.env["edi.backend"].create(
            {
                "name": "Test WMS",
                "backend_type_id": backend_type.id,
                "warehouse_id": cls.warehouse.id,
            }
        )
        cls.exchange_type_delivery_create = cls.env["edi.exchange.type"].create(
            {
                "name": "Test WMS delivery",
                "code": "test_edi_wms_stock_delivery_oca.delivery_create",
                "direction": "output",
                "backend_type_id": backend_type.id,
                "backend_id": cls.backend.id,
                "exchange_file_ext": "json",
                "send_model_id": cls.env["ir.model"]
                .search([("is_edi_sender", "=", True)], limit=1)
                .id,
            }
        )
        cls.exchange_type_delivery_confirm = cls.env["edi.exchange.type"].create(
            {
                "name": "Test WMS delivery confirmation",
                "code": "test_edi_wms_stock_delivery_oca.delivery_confirm",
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
            [("warehouse_id", "=", cls.warehouse.id), ("code", "=", "outgoing")]
        ).edi_wms_exchange_type_id = cls.exchange_type_delivery_create

    @classmethod
    def _add_stock(cls, product, qty, location=None, lot_name=None):
        """Add stock quant for a product in the default output location."""
        if location is None:
            location = cls.warehouse.lot_stock_id
        lot = None
        if lot_name:
            lot = cls.env["stock.lot"].search(
                [("product_id", "=", product.id), ("name", "=", lot_name)]
            )
            if not lot:
                lot = cls.env["stock.lot"].create(
                    {
                        "product_id": product.id,
                        "name": lot_name,
                    }
                )
        cls.env["stock.quant"]._update_available_quantity(
            product, location, qty, lot_id=lot
        )

    @classmethod
    def _make_outgoing_picking(cls, lines_spec, picking_policy="direct"):
        """Create a sales order and its outbound pickings."""
        sale_order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "picking_policy": picking_policy,
                "order_line": [
                    Command.create(
                        {
                            "product_id": line_spec[0].id,
                            "product_uom_qty": line_spec[1],
                            "product_uom_id": line_spec[0].uom_id.id,
                            "price_unit": line_spec[0].list_price,
                        }
                    )
                    for line_spec in lines_spec
                ],
            }
        )
        sale_order.action_confirm()
        picking = sale_order.picking_ids
        picking.action_renumber_lines_positions()
        # Return outbound pickings
        return picking

    @classmethod
    def _make_incoming_picking(cls, lines_spec):
        """Create a purchase order and its inbound picking"""
        purchase_order = cls.env["purchase.order"].create(
            {
                "partner_id": cls.supplier.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": line_spec[0].id,
                            "product_uom_qty": line_spec[1],
                            "product_uom_id": line_spec[0].uom_id.id,
                            "price_unit": line_spec[0].standard_price,
                        }
                    )
                    for line_spec in lines_spec
                ],
            }
        )
        purchase_order.button_confirm()
        # Return outbound pickings
        return purchase_order.picking_ids

    def _delivery_records_for(self, picking):
        """Search for delivery EDI records for a given picking."""
        return self.env["edi.exchange.record"].search(
            [
                ("model", "=", picking._name),
                ("res_id", "=", picking.id),
                ("type_id", "=", self.exchange_type_delivery_create.id),
            ]
        )

    @classmethod
    def _create_confirm_message(cls, json_payload):
        """Create the exchange record of a delivery confirmation with the payload."""
        record = cls.backend.create_record(
            cls.exchange_type_delivery_confirm.code,
            {"edi_exchange_state": "input_received"},
        )
        record._set_file_content(json.dumps(json_payload))
        return record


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


class StockDeliveryLockTestCommon(StockDeliveryTestCommon):
    """Deliveries sent to the WMS, with the lock of the sent records active.

    The tests are skipped when `edi_wms_stock_lock_output_oca` is not installed.
    Those about the batches need `edi_wms_stock_lock_batch_output_oca` too.
    """

    @classmethod
    def setUpClass(cls):
        """Skip the tests when the lock of the sent records is not there."""
        super().setUpClass()
        lock_module = cls.env["ir.module.module"].search(
            [
                ("name", "=", "edi_wms_stock_lock_output_oca"),
                ("state", "=", "installed"),
            ]
        )
        if not lock_module:
            raise SkipTest("edi_wms_stock_lock_output_oca is not installed")
        cls.exchange_type_delivery_create.lock_record_on_send = True

    def _lock(self, record):
        """Flag `record` as exported and create its exchange, already sent."""
        record.wms_exported = True
        self.backend.create_record(
            self.exchange_type_delivery_create.code,
            {
                "model": record._name,
                "res_id": record.id,
                "edi_exchange_state": "output_sent",
            },
        )
