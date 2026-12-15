# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import fields
from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests import tagged
from odoo.tests.common import new_test_user

from .common import (
    StockReceptionLockTestCommon,
    StockReceptionTestCommon,
    skip_without_batch_lock,
)


class WmsExportedUsersMixin:
    """The users changing the records of the tests."""

    @classmethod
    def setUpClass(cls):
        """Create the user without the right to bypass the lock."""
        super().setUpClass()
        cls.stock_user = new_test_user(
            cls.env,
            login="wms_stock_user",
            groups="base.group_user,stock.group_stock_user",
        )
        cls.stock_manager = new_test_user(
            cls.env,
            login="wms_stock_manager",
            groups="base.group_user,stock.group_stock_manager",
        )
        cls.purchase_user = new_test_user(
            cls.env,
            login="wms_purchase_user",
            groups="base.group_user,purchase.group_purchase_user,"
            "stock.group_stock_user",
        )

    def _write_as_user(self, record, vals, user=None):
        """Write `vals` on `record` as `user` (a stock user by default)."""
        if user is None:
            user = self.stock_user
        return record.with_user(user).write(vals)


# Run once every module is loaded: the receipts are regrouped by date by
# modules installed after this one.
@tagged("post_install", "-at_install")
class TestWmsExportedLock(WmsExportedUsersMixin, StockReceptionLockTestCommon):
    """The records sent to the WMS are locked.

    The lock comes from `edi_wms_stock_lock_output_oca`: the tests are skipped
    when it is not installed.
    """

    def test_exported_picking_blocks_update_on_locked_fields(self):
        """The locked fields of an exported transfer cannot be changed."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        original_scheduled_date = incoming_picking.scheduled_date
        self._lock(incoming_picking)

        new_scheduled_date = fields.Datetime.add(original_scheduled_date, days=1)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                incoming_picking, {"scheduled_date": new_scheduled_date}
            )

    def test_exported_picking_allows_update_on_unlocked_fields(self):
        """The other fields of an exported transfer can be changed."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        self._lock(incoming_picking)

        self._write_as_user(incoming_picking, {"origin": "WMS note"})

        self.assertEqual(incoming_picking.origin, "WMS note")

    @skip_without_batch_lock
    def test_exported_batch_blocks_update_on_locked_fields(self):
        """The locked fields of an exported batch cannot be changed."""
        incoming_picking_1 = self._make_incoming_picking([(self.product, 100)])
        incoming_picking_2 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        original_scheduled_date = incoming_batch.scheduled_date
        self._lock(incoming_batch)
        new_scheduled_date = fields.Datetime.add(original_scheduled_date, days=1)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(incoming_batch, {"scheduled_date": new_scheduled_date})

    def test_exported_batch_allows_update_on_unlocked_fields(self):
        """The other fields of an exported batch can be changed."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        incoming_batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set([incoming_picking.id])]}
        )
        self._lock(incoming_batch)

        self._write_as_user(incoming_batch, {"description": "WMS batch description"})

        self.assertEqual(incoming_batch.description, "WMS batch description")

    def test_exported_picking_blocks_create_new_move(self):
        """A move cannot be added to an exported transfer."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        self._lock(incoming_picking)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                incoming_picking,
                {
                    "move_ids": [
                        Command.create(
                            {
                                "product_id": self.product.id,
                                "product_uom_qty": 10.0,
                                "product_uom": self.product.uom_id.id,
                            }
                        )
                    ]
                },
            )

    def test_exported_picking_blocks_purchase_line_qty_zero(self):
        """A purchase line of an exported receipt cannot be set to zero."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        self._lock(incoming_picking)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                incoming_picking.move_ids.purchase_line_id,
                {"product_qty": 0},
                self.purchase_user,
            )

    def test_exported_picking_blocks_delete_move(self):
        """A move of an exported transfer cannot be deleted."""
        incoming_picking = self._make_incoming_picking(
            [(self.product, 100), (self.product_lot, 50)]
        )
        # Unlink existing move lines to ensure the validation is triggered by the
        #  deletion of the stock.move and not by a recomputation triggered by the
        #  removal of the stock.move.line
        incoming_picking.move_ids.move_line_ids.unlink()
        self._lock(incoming_picking)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                incoming_picking,
                {"move_ids": [Command.delete(incoming_picking.move_ids[1].id)]},
                self.stock_manager,
            )

    @skip_without_batch_lock
    def test_exported_batch_blocks_add_picking(self):
        """A transfer cannot be added to an exported batch."""
        incoming_picking_1 = self._make_incoming_picking([(self.product, 100)])
        incoming_picking_2 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_picking_3 = self._make_incoming_picking([(self.product_expiry, 100)])
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.read(["scheduled_date"])
        self._lock(incoming_batch)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                incoming_batch, {"picking_ids": [Command.link(incoming_picking_3.id)]}
            )

    @skip_without_batch_lock
    def test_exported_batch_blocks_remove_picking(self):
        """A transfer cannot be removed from an exported batch."""
        incoming_picking_1 = self._make_incoming_picking([(self.product, 100)])
        incoming_picking_2 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.read(["scheduled_date"])
        self._lock(incoming_batch)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                incoming_batch, {"picking_ids": [Command.unlink(incoming_picking_2.id)]}
            )

    def test_exported_picking_blocks_deadline_change(self):
        """The deadline of an exported receipt cannot be changed."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        self._lock(incoming_picking)
        move = incoming_picking.move_ids

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                move, {"date_deadline": fields.Datetime.add(move.date_deadline, days=2)}
            )


# Run once every module is loaded: the receipts are regrouped by date by
# modules installed after this one.
@tagged("post_install", "-at_install")
class TestWmsExported(WmsExportedUsersMixin, StockReceptionTestCommon):
    """The receipts exported to the WMS keep their dates."""

    def _export(self, picking):
        """Flag ``picking`` as exported, as the export does once the receipt is saved.

        Nothing is left to recompute on it, which the lock would refuse.
        """
        self.env.flush_all()
        picking.wms_exported = True

    def _make_dated_purchase_order(self, lines_spec):
        """Confirm a purchase order of ``(product, quantity, date_planned)`` lines.

        There is one receipt per date.
        """
        purchase_order = self._make_purchase_order(
            [(product, quantity) for product, quantity, __ in lines_spec]
        )
        for line, (__, __, date_planned) in zip(
            purchase_order.order_line, lines_spec, strict=True
        ):
            line.date_planned = date_planned
        purchase_order.button_confirm()
        return purchase_order

    def test_exported_picking_keeps_moves_on_planned_date_change(self):
        """The moves of an exported receipt keep their dates on an order line change."""
        # Two lines, so that postponing one would take it off the receipt
        incoming_picking = self._make_incoming_picking(
            [(self.product, 100), (self.product_2, 50)]
        )
        incoming_picking.wms_exported = True
        moves = incoming_picking.move_ids
        move = moves[1]
        deadline = move.date_deadline
        purchase_line = move.purchase_line_id
        new_date = fields.Datetime.add(purchase_line.date_planned, days=5)

        self._write_as_user(
            purchase_line, {"date_planned": new_date}, self.purchase_user
        )

        self.assertEqual(purchase_line.date_planned, new_date)
        self.assertEqual(incoming_picking.move_ids, moves)
        self.assertEqual(move.date_deadline, deadline)
        self.assertEqual(incoming_picking.state, "assigned")

    def test_planned_date_change_does_not_join_exported_picking(self):
        """A new planned date does not add the moves to an exported receipt."""
        date_sent = fields.Datetime.add(fields.Datetime.now(), days=3)
        purchase_order = self._make_dated_purchase_order(
            [
                (self.product, 100, date_sent),
                (self.product_2, 50, fields.Datetime.add(date_sent, days=5)),
            ]
        )
        line_sent, line_moved = purchase_order.order_line
        sent_picking = line_sent.move_ids.picking_id
        self._export(sent_picking)

        self._write_as_user(line_moved, {"date_planned": date_sent}, self.purchase_user)

        self.assertEqual(sent_picking.move_ids, line_sent.move_ids)
        self.assertFalse(line_moved.move_ids.picking_id.wms_exported)

    def test_deadline_change_does_not_join_exported_picking(self):
        """A new deadline does not add the moves to an exported receipt."""
        date_sent = fields.Datetime.add(fields.Datetime.now(), days=3)
        date_open = fields.Datetime.add(date_sent, days=5)
        purchase_order = self._make_dated_purchase_order(
            [
                (self.product, 100, date_sent),
                (self.product_2, 50, date_open),
                (self.product_lot, 10, date_open),
            ]
        )
        line_sent, __, line_moved = purchase_order.order_line
        sent_picking = line_sent.move_ids.picking_id
        self._export(sent_picking)

        self._write_as_user(line_moved.move_ids, {"date_deadline": date_sent})

        self.assertEqual(sent_picking.move_ids, line_sent.move_ids)
        self.assertFalse(line_moved.move_ids.picking_id.wms_exported)
        self.assertEqual(line_moved.date_planned, date_open)

    def test_qty_increase_does_not_join_exported_picking(self):
        """A quantity increase does not add a move to an exported receipt."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        self._export(incoming_picking)
        purchase_line = incoming_picking.move_ids.purchase_line_id

        self._write_as_user(purchase_line, {"product_qty": 150}, self.purchase_user)

        self.assertEqual(sum(incoming_picking.move_ids.mapped("product_uom_qty")), 100)
        new_move = purchase_line.move_ids - incoming_picking.move_ids
        self.assertEqual(new_move.product_uom_qty, 50)
        self.assertFalse(new_move.picking_id.wms_exported)

    def test_linked_move_deadline_change_keeps_exported_picking(self):
        """The deadline of a linked move does not change the exported receipt."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        receipt_move = incoming_picking.move_ids
        deadline = receipt_move.date_deadline
        delivery_move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "product_uom_qty": 10.0,
                "product_uom": self.product.uom_id.id,
                "location_id": self.stock_location.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                "picking_type_id": self.warehouse.out_type_id.id,
                "date_deadline": deadline,
            }
        )
        receipt_move.move_dest_ids = [Command.link(delivery_move.id)]
        incoming_picking.wms_exported = True

        self._write_as_user(
            delivery_move, {"date_deadline": fields.Datetime.add(deadline, days=2)}
        )

        self.assertEqual(receipt_move.date_deadline, deadline)

    def test_planned_date_change_keeps_linked_move_of_exported_picking(self):
        """A new planned date does not change the linked move of an exported receipt."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        receipt_move = incoming_picking.move_ids
        deadline = receipt_move.date_deadline
        delivery_move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "product_uom_qty": 10.0,
                "product_uom": self.product.uom_id.id,
                "location_id": self.stock_location.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                "picking_type_id": self.warehouse.out_type_id.id,
                "date_deadline": deadline,
            }
        )
        receipt_move.move_dest_ids = [Command.link(delivery_move.id)]
        self._export(incoming_picking)
        purchase_line = receipt_move.purchase_line_id

        self._write_as_user(
            purchase_line,
            {"date_planned": fields.Datetime.add(deadline, days=5)},
            self.purchase_user,
        )

        self.assertEqual(receipt_move.date_deadline, deadline)
        self.assertEqual(delivery_move.date_deadline, deadline)
