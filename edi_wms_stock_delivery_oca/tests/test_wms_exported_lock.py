# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import fields
from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests.common import new_test_user

from .common import StockDeliveryLockTestCommon, skip_without_batch_lock


class TestWmsExportedLock(StockDeliveryLockTestCommon):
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

    def _write_as_user(self, record, vals, user=None):
        """Write the values on the record as a user subject to the lock."""
        if user is None:
            user = self.stock_user
        return record.with_user(user).write(vals)

    def test_exported_picking_blocks_update_on_locked_fields(self):
        """The locked fields of an exported transfer cannot be changed."""
        outgoing_picking = self._make_outgoing_picking([(self.product, 100)])
        original_scheduled_date = outgoing_picking.scheduled_date
        self._lock(outgoing_picking)

        new_scheduled_date = fields.Datetime.add(original_scheduled_date, days=1)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                outgoing_picking, {"scheduled_date": new_scheduled_date}
            )

    def test_exported_picking_allows_update_on_unlocked_fields(self):
        """The other fields of an exported transfer can be changed."""
        outgoing_picking = self._make_outgoing_picking([(self.product, 100)])
        self._lock(outgoing_picking)

        self._write_as_user(outgoing_picking, {"origin": "WMS note"})

        self.assertEqual(outgoing_picking.origin, "WMS note")

    @skip_without_batch_lock
    def test_exported_batch_blocks_update_on_locked_fields(self):
        """The locked fields of an exported batch cannot be changed."""
        outgoing_picking_1 = self._make_outgoing_picking([(self.product, 100)])
        outgoing_picking_2 = self._make_outgoing_picking([(self.product_lot, 100)])
        outgoing_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([outgoing_picking_1.id, outgoing_picking_2.id])
                ]
            }
        )
        original_scheduled_date = outgoing_batch.scheduled_date
        self._lock(outgoing_batch)
        new_scheduled_date = fields.Datetime.add(original_scheduled_date, days=1)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(outgoing_batch, {"scheduled_date": new_scheduled_date})

    def test_exported_batch_allows_update_on_unlocked_fields(self):
        """The other fields of an exported batch can be changed."""
        outgoing_picking = self._make_outgoing_picking([(self.product, 100)])
        outgoing_batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set([outgoing_picking.id])]}
        )
        self._lock(outgoing_batch)

        self._write_as_user(outgoing_batch, {"description": "WMS batch description"})

        self.assertEqual(outgoing_batch.description, "WMS batch description")

    def test_exported_picking_blocks_create_new_move(self):
        """A move cannot be added to an exported transfer."""
        outgoing_picking = self._make_outgoing_picking([(self.product, 100)])
        self._lock(outgoing_picking)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                outgoing_picking,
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

    def test_exported_picking_blocks_delete_move(self):
        """A move of an exported transfer cannot be deleted."""
        outgoing_picking = self._make_outgoing_picking(
            [(self.product, 100), (self.product_lot, 50)]
        )

        outgoing_picking.read()
        outgoing_picking.move_ids.read()
        self._lock(outgoing_picking)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                outgoing_picking,
                {"move_ids": [Command.delete(outgoing_picking.move_ids[1].id)]},
                self.stock_manager,
            )

    @skip_without_batch_lock
    def test_exported_batch_blocks_add_picking(self):
        """A transfer cannot be added to an exported batch."""
        outgoing_picking_1 = self._make_outgoing_picking([(self.product, 100)])
        outgoing_picking_2 = self._make_outgoing_picking([(self.product_lot, 100)])
        outgoing_picking_3 = self._make_outgoing_picking([(self.product_expiry, 100)])
        outgoing_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([outgoing_picking_1.id, outgoing_picking_2.id])
                ]
            }
        )
        outgoing_batch.read(["scheduled_date"])
        self._lock(outgoing_batch)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                outgoing_batch, {"picking_ids": [Command.link(outgoing_picking_3.id)]}
            )

    @skip_without_batch_lock
    def test_exported_batch_blocks_remove_picking(self):
        """A transfer cannot be removed from an exported batch."""
        outgoing_picking_1 = self._make_outgoing_picking([(self.product, 100)])
        outgoing_picking_2 = self._make_outgoing_picking([(self.product_lot, 100)])
        outgoing_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([outgoing_picking_1.id, outgoing_picking_2.id])
                ]
            }
        )
        outgoing_batch.read(["scheduled_date"])
        self._lock(outgoing_batch)

        with self.assertRaisesRegex(ValidationError, "This record is locked"):
            self._write_as_user(
                outgoing_batch, {"picking_ids": [Command.unlink(outgoing_picking_2.id)]}
            )
