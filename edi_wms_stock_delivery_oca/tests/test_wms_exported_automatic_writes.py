# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import fields
from odoo.exceptions import ValidationError
from odoo.orm.commands import Command
from odoo.tests.common import new_test_user

from .common import StockDeliveryLockTestCommon, skip_without_batch_lock


class TestWmsExportedAutomaticWrites(StockDeliveryLockTestCommon):
    """The automatic writes on exported records are not stopped by the lock.

    The WMS confirmation is applied by an integration user, who does not
    belong to the group bypassing the lock: what the confirmation changes on
    the exported records (batch detach, cancel, backorders, dates) must work
    for it, with the lock active.
    """

    @classmethod
    def setUpClass(cls):
        """Create the user without the right to bypass the lock."""
        super().setUpClass()
        cls.stock_user = new_test_user(
            cls.env,
            login="wms_auto_stock_user",
            groups="base.group_user,stock.group_stock_user",
        )
        cls._add_stock(cls.product, 50)
        cls._add_stock(cls.product_lot, 50, lot_name="LOT-1")

    def _make_exported_batch(self):
        """Return an exported batch of two deliveries."""
        picking_1 = self._make_outgoing_picking([(self.product, 3)])
        picking_2 = self._make_outgoing_picking([(self.product_lot, 5)])
        batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set([picking_1.id, picking_2.id])]}
        )
        batch.action_confirm()
        batch.action_renumber_lines_positions()
        batch._edi_wms_export(self.exchange_type_delivery_create)
        self._lock(batch)
        return batch

    def test_detach_backorders_from_exported_batch(self):
        """The backorders leave the exported batch, without the bypass group."""
        batch = self._make_exported_batch()
        backorder = batch.picking_ids[:1]
        self.assertTrue(backorder.move_ids.batch_position)
        backorder.with_user(
            self.stock_user
        )._edi_wms_detach_backorders_from_exported_batch()
        self.assertFalse(backorder.batch_id)
        self.assertFalse(backorder.move_ids.batch_position)
        self.env.flush_all()

    def test_cancel_unconfirmed_in_exported_batch(self):
        """A delivery with nothing confirmed is cancelled in an exported batch."""
        batch = self._make_exported_batch()
        picking = batch.picking_ids[:1]
        picking.with_user(self.stock_user)._edi_wms_cancel_unconfirmed()
        self.env.flush_all()
        self.assertEqual(picking.state, "cancel")

    def test_validate_exported_batch_with_backorder(self):
        """The partial validation of an exported batch creates its backorders.

        Scenario:
            1. An exported batch has two deliveries.
            2. The WMS confirms one of them partially and nothing of the
               other, and a user validates the batch.
        Expected:
            - No error: the backorder is created, the empty delivery is
              cancelled.
        """
        batch = self._make_exported_batch()
        picking_1, picking_2 = batch.picking_ids.sorted("id")
        picking_1.move_ids.quantity = 1
        picking_2._edi_wms_cancel_unconfirmed()
        picking_1.with_user(self.stock_user).with_context(
            skip_backorder=True
        )._edi_wms_validate_delivery()
        self.assertEqual(picking_1.state, "done")
        self.assertTrue(picking_1.backorder_ids)
        picking_1.backorder_ids.with_user(
            self.stock_user
        )._edi_wms_detach_backorders_from_exported_batch()
        self.assertFalse(picking_1.backorder_ids.batch_id)

    def test_dates_follow_the_moves(self):
        """The dates of the exported records follow the dates of their moves."""
        batch = self._make_exported_batch()
        picking = batch.picking_ids[:1]
        new_date = fields.Datetime.add(picking.scheduled_date, days=3)
        picking.move_ids.with_user(self.stock_user).date = new_date
        self.env.flush_all()
        self.assertEqual(picking.scheduled_date, new_date)
        self.assertTrue(batch.scheduled_date)

    def test_validate_exported_picking_with_backorder(self):
        """The partial validation of a delivery sent alone creates its backorder."""
        picking = self._make_outgoing_picking([(self.product, 5)])
        picking.action_confirm()
        self._lock(picking)
        picking.move_ids.quantity = 2
        picking.with_user(self.stock_user).with_context(
            skip_backorder=True
        )._edi_wms_validate_delivery()
        self.assertEqual(picking.state, "done")
        self.assertEqual(picking.backorder_ids.move_ids.product_uom_qty, 3)

    def test_cancel_unconfirmed_exported_picking(self):
        """A delivery sent with nothing confirmed is cancelled."""
        picking = self._make_outgoing_picking([(self.product, 5)])
        picking.action_confirm()
        self._lock(picking)
        picking.with_user(self.stock_user)._edi_wms_cancel_unconfirmed()
        self.env.flush_all()
        self.assertEqual(picking.state, "cancel")

    @skip_without_batch_lock
    def test_lock_still_active(self):
        """The records stay locked for a change that is not the confirmation."""
        batch = self._make_exported_batch()
        picking = batch.picking_ids[:1]
        with self.assertRaisesRegex(ValidationError, "^This record is locked"):
            picking.move_ids.with_user(self.stock_user).product_uom_qty = 20
