# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from unittest.mock import patch

from odoo import Command, fields

from .common import CONTENT_LOGGER, StockReceptionTestCommon


class TestStockPickingReception(StockReceptionTestCommon):
    def test_standard_reception(self):
        """A reception receives the reported quantity on the matching move."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        move = incoming_picking.move_ids
        reception_json = self._reception_json(
            move, 20, purchase_order_number=move.purchase_line_id.order_id.name
        )
        captured_record = self._process_incoming_messages([reception_json])
        self.assertEqual(len(captured_record), 1)
        self.assertEqual(captured_record.content, reception_json)
        self.assertEqual(captured_record.content_ref, incoming_picking.name)
        self.assertEqual(
            captured_record.name,
            f"{captured_record.content_ref} - "
            f"{captured_record.exchange_record_id.identifier}",
        )

        self.assertFalse(incoming_picking.backorder_ids)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        processed = incoming_picking.backorder_ids
        self.assertEqual(len(processed), 1)
        self.assertEqual(processed.state, "done")
        self.assertEqual(len(processed.move_ids), 1)
        self.assertEqual(
            processed.move_ids.quantity,
            reception_json.get("quantity"),
        )
        self.assertEqual(incoming_picking.state, "assigned")
        self.assertEqual(incoming_picking.move_ids.quantity, 80)

    def test_reception_without_purchase_order(self):
        """A reception is matched on a receipt that has no purchase order."""
        incoming_picking = self._make_incoming_picking(
            [(self.product, 100)], with_purchase_order=False
        )
        self.assertFalse(incoming_picking.move_ids.purchase_line_id)
        self.assertEqual(incoming_picking.state, "assigned")
        reception_json = self._reception_json(incoming_picking.move_ids, 100, uom="PCE")
        captured_record = self._process_incoming_messages([reception_json])
        self.assertEqual(len(captured_record), 1)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertFalse(captured_record.error)
        self.assertEqual(incoming_picking.state, "done")

    def test_reception_purchase_order_number_boolean_false(self):
        """A purchase order number set to false matches a receipt without order."""
        incoming_picking = self._make_incoming_picking(
            [(self.product, 100)], with_purchase_order=False
        )
        self.assertFalse(incoming_picking.move_ids.purchase_line_id)
        reception_json = self._reception_json(
            incoming_picking.move_ids, 100, purchase_order_number=False
        )
        captured_record = self._process_incoming_messages([reception_json])
        self.assertEqual(len(captured_record), 1)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertFalse(captured_record.error)
        self.assertEqual(incoming_picking.state, "done")

    def test_reception_unmatched_move_error_message(self):
        """A reception matching no move is marked with the error message."""
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        reception_json = self._reception_json(
            incoming_picking.move_ids, 20, position="no-such-position"
        )
        captured_record = self._process_incoming_messages([reception_json])
        self.assertEqual(len(captured_record), 1)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertIn(incoming_picking.name, captured_record.error)
        self.assertIn("no-such-position", captured_record.error)
        self.assertIn(
            incoming_picking.move_ids.product_id.default_code, captured_record.error
        )
        self.assertEqual(incoming_picking.state, "assigned")

    def test_lot_reception(self):
        """A reception of a tracked product sets the lot of the move line."""
        incoming_picking = self._make_incoming_picking(
            [(self.product_lot, 100), (self.product_expiry, 100)]
        )
        move_lot, move_expiry = incoming_picking.move_ids
        reception_jsons = [
            self._reception_json(
                move_lot,
                20,
                purchase_order_number=move_lot.purchase_line_id.order_id.name,
                lot="LOT-00001",
            ),
            self._reception_json(
                move_expiry,
                50,
                purchase_order_number=move_expiry.purchase_line_id.order_id.name,
                expiry_date="2066-06-06",
            ),
        ]
        captured_records = self._process_incoming_messages(
            [reception_jsons[0]], [reception_jsons[1]]
        )
        self.assertEqual(len(captured_records), 2)

        self.assertFalse(incoming_picking.backorder_ids)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        # Both receptions are handled through same picking
        processed = incoming_picking.backorder_ids
        self.assertEqual(len(processed), 1)
        self.assertEqual(processed.state, "done")
        self.assertEqual(len(processed.move_ids), 2)
        for move, reception_json in zip(
            processed.move_ids, reception_jsons, strict=False
        ):
            self.assertEqual(move.product_id.default_code, reception_json["product"])
            self.assertEqual(move.quantity, reception_json["quantity"])

    def test_lot_reception_batch_partial_pick(self):
        """A partial reception of a lot on a batch receives the reported quantity."""
        incoming_picking_1 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_picking_2 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.action_renumber_lines_positions()
        incoming_batch.wms_exported = True
        self.assertEqual(len(incoming_batch.wms_exported_picking_ids), 2)
        self.assertTrue(
            all(
                move.batch_position
                for move in incoming_batch.wms_exported_picking_ids.move_ids
            )
        )
        # Same product at the same position in both pickings, and no
        # purchase_order_number to disambiguate: two moves match —
        # each picking is numbered independently on creation, so
        # position alone cannot tell them apart; batch_position must.
        self.assertTrue(incoming_picking_1.move_ids.mapped("position"))
        self.assertEqual(
            incoming_picking_1.move_ids.mapped("position"),
            incoming_picking_2.move_ids.mapped("position"),
        )
        reception_json = self._reception_json(
            incoming_picking_1.move_ids,
            100,
            reference=incoming_batch.name,
            position=incoming_picking_1.move_ids.batch_position,
            uom="PCE",
            lot="LOT-00001",
        )
        captured_record = self._process_incoming_messages([reception_json])
        self.assertEqual(len(captured_record), 1)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        processed_picking = incoming_batch.wms_exported_picking_ids.filtered(
            lambda picking: picking.state == "done"
        )
        # A fully processed picking now correctly stays in
        # `batch.picking_ids`, so it can no longer be told apart from the
        # still-open one via `wms_exported_picking_ids - picking_ids`.
        self.assertEqual(processed_picking.state, "done")
        self.assertEqual(
            processed_picking.move_ids.product_id.default_code,
            reception_json["product"],
        )
        self.assertEqual(
            processed_picking.move_ids.quantity, reception_json["quantity"]
        )

    def test_lot_reception_batch_partial_move(self):
        """A partial reception of a lot on a batch splits the move."""
        incoming_picking_1 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_picking_2 = self._make_incoming_picking([(self.product_lot, 100)])
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.action_renumber_lines_positions()
        incoming_batch.wms_exported = True
        self.assertEqual(len(incoming_batch.wms_exported_picking_ids), 2)
        self.assertTrue(
            all(
                move.batch_position
                for move in incoming_batch.wms_exported_picking_ids.move_ids
            )
        )
        # Same product at the same position in both pickings, and no
        # purchase_order_number to disambiguate: two moves match —
        # each picking is numbered independently on creation, so
        # position alone cannot tell them apart; batch_position must.
        self.assertTrue(incoming_picking_1.move_ids.mapped("position"))
        self.assertEqual(
            incoming_picking_1.move_ids.mapped("position"),
            incoming_picking_2.move_ids.mapped("position"),
        )
        reception_json = self._reception_json(
            incoming_picking_1.move_ids,
            50,
            reference=incoming_batch.name,
            position=incoming_picking_1.move_ids.batch_position,
            uom="PCE",
            lot="LOT-00001",
        )
        captured_record = self._process_incoming_messages([reception_json])
        self.assertEqual(len(captured_record), 1)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        processed_picking = incoming_batch.wms_exported_picking_ids.backorder_ids
        self.assertEqual(processed_picking.state, "done")
        self.assertEqual(
            processed_picking.move_ids.product_id.default_code,
            reception_json["product"],
        )
        self.assertEqual(
            processed_picking.move_ids.quantity, reception_json["quantity"]
        )

    def test_lot_reception_batch_partial_mixed(self):
        """Several partial receptions of lots on a batch are all received."""
        incoming_picking_1 = self._make_incoming_picking(
            [(self.product_lot, 100), (self.product_lot, 200)]
        )
        incoming_picking_2 = self._make_incoming_picking(
            [(self.product_lot, 100), (self.product_lot, 200)]
        )
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        incoming_batch.action_renumber_lines_positions()
        incoming_batch.wms_exported = True
        self.assertEqual(len(incoming_batch.wms_exported_picking_ids), 2)
        self.assertTrue(
            all(
                move.batch_position
                for move in incoming_batch.wms_exported_picking_ids.move_ids
            )
        )
        # Same product at the same position in both pickings, and no
        # purchase_order_number to disambiguate: two moves match —
        # each picking is numbered independently on creation, so
        # position alone cannot tell them apart; batch_position must.
        self.assertTrue(incoming_picking_1.move_ids.mapped("position"))
        self.assertEqual(
            incoming_picking_1.move_ids.mapped("position"),
            incoming_picking_2.move_ids.mapped("position"),
        )
        reception_json = [
            self._reception_json(
                move,
                100,
                reference=incoming_batch.name,
                position=move.batch_position,
                uom="PCE",
                lot=lot,
            )
            for move, lot in [
                (incoming_picking_1.move_ids[1], "LOT-00001"),
                (incoming_picking_2.move_ids[0], "LOT-00002"),
            ]
        ]
        captured_record = self._process_incoming_messages(reception_json)
        self.assertEqual(len(captured_record), 2)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        processed_pickings = incoming_batch.wms_exported_picking_ids.backorder_ids
        self.assertEqual(len(processed_pickings), 2)
        for processed, recept_json in zip(
            processed_pickings, reception_json, strict=False
        ):
            self.assertEqual(processed.state, "done")
            self.assertEqual(
                processed.move_ids.product_id.default_code,
                recept_json["product"],
            )
            self.assertEqual(processed.move_ids.quantity, recept_json["quantity"])

    def test_reception_full_picking(self):
        """The reception of every line of a receipt validates it."""
        incoming_picking = self._make_incoming_picking(
            [(self.product, 100), (self.product_lot, 100), (self.product_expiry, 100)]
        )
        move, move_lot, move_expiry = incoming_picking.move_ids
        self._process_incoming_messages(
            [
                self._reception_json(
                    move_lot,
                    100,
                    purchase_order_number=move_lot.purchase_line_id.order_id.name,
                    lot="LOT-00001",
                )
            ],
            [
                self._reception_json(
                    move,
                    100,
                    purchase_order_number=move.purchase_line_id.order_id.name,
                )
            ],
            [
                self._reception_json(
                    move_expiry,
                    100,
                    purchase_order_number=move_expiry.purchase_line_id.order_id.name,
                    expiry_date="2066-06-06",
                )
            ],
        )
        self.assertEqual(incoming_picking.state, "assigned")
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertFalse(incoming_picking.backorder_ids)
        self.assertEqual(incoming_picking.state, "done")

    def test_reception_batch_picking(self):
        """The reception of every receipt of a batch validates the batch."""
        incoming_picking_1 = self._make_incoming_picking([(self.product, 100)])
        incoming_picking_2 = self._make_incoming_picking(
            [(self.product, 100), (self.product_lot, 50)]
        )
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        move_1 = incoming_picking_1.move_ids
        move_2_lot = incoming_picking_2.move_ids[1]
        self._process_incoming_messages(
            [
                self._reception_json(
                    move_2_lot,
                    50,
                    reference=incoming_batch.name,
                    purchase_order_number=move_2_lot.purchase_line_id.order_id.name,
                    lot="LOT-00001",
                )
            ],
            [
                self._reception_json(
                    move_1,
                    100,
                    reference=incoming_batch.name,
                    purchase_order_number=move_1.purchase_line_id.order_id.name,
                )
            ],
        )
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(incoming_picking_1.state, "done")
        self.assertEqual(incoming_picking_2.state, "assigned")
        backorder_2 = incoming_picking_2.backorder_ids
        self.assertEqual(backorder_2.state, "done")

    def test_reception_batch_partial(self):
        """A partial reception of a batch validates the received part."""
        incoming_picking_1 = self._make_incoming_picking(
            [(self.product, 10), (self.product_2, 20)]
        )
        incoming_picking_2 = self._make_incoming_picking(
            [(self.product, 30), (self.product_2, 40)]
        )
        incoming_batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [
                    Command.set([incoming_picking_1.id, incoming_picking_2.id])
                ]
            }
        )
        reception_jsons = [
            self._reception_json(
                move,
                quantity,
                reference=incoming_batch.name,
                purchase_order_number=move.purchase_line_id.order_id.name,
            )
            for move, quantity in zip(
                incoming_picking_1.move_ids | incoming_picking_2.move_ids,
                [10, 5, 7, 40],
                strict=False,
            )
        ]
        self._process_incoming_messages(reception_jsons)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        backorders = incoming_picking_1.backorder_ids | incoming_picking_2.backorder_ids
        self.assertEqual(len(backorders), 2)
        self.assertEqual(set(backorders.mapped("state")), {"done"})
        self.assertEqual(incoming_picking_1.state, "assigned")
        self.assertEqual(incoming_picking_2.state, "assigned")

    def test_reception_stock_type_change_full_picking(self):
        """A receipt fully received in another stock type goes to its location."""
        incoming_picking = self._make_incoming_picking([(self.product, 10)])
        move = incoming_picking.move_ids
        self._process_incoming_messages(
            [
                self._reception_json(
                    move,
                    10,
                    purchase_order_number=move.purchase_line_id.order_id.name,
                    stock_type="quality",
                )
            ]
        )

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertFalse(incoming_picking.backorder_ids)
        self.assertEqual(incoming_picking.state, "done")
        self.assertEqual(
            incoming_picking.move_ids.location_dest_id,
            self.warehouse.wh_qc_stock_loc_id,
        )

    def test_reception_stock_type_change_partial_picking(self):
        """A receipt partly received in another stock type is split in a backorder."""
        incoming_picking = self._make_incoming_picking([(self.product, 10)])
        move = incoming_picking.move_ids
        self._process_incoming_messages(
            [
                self._reception_json(
                    move,
                    5,
                    purchase_order_number=move.purchase_line_id.order_id.name,
                    stock_type="quality",
                )
            ]
        )

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        backorder = incoming_picking.backorder_ids
        self.assertEqual(len(backorder), 1)
        self.assertEqual(backorder.state, "done")
        self.assertEqual(
            backorder.move_ids.location_dest_id, self.warehouse.wh_qc_stock_loc_id
        )

        self.assertEqual(incoming_picking.state, "assigned")
        self.assertEqual(incoming_picking.move_ids.quantity, 5)
        self.assertEqual(
            incoming_picking.move_ids.location_dest_id, self.warehouse.lot_stock_id
        )

    def test_reception_stock_type_conflict(self):
        """Receptions of one move in two stock types are split in transfers."""
        incoming_picking = self._make_incoming_picking([(self.product, 10)])
        move = incoming_picking.move_ids
        captured_records = self._process_incoming_messages(
            *(
                [
                    self._reception_json(
                        move,
                        5,
                        purchase_order_number=move.purchase_line_id.order_id.name,
                        stock_type=stock_type,
                    )
                ]
                for stock_type in ["quality", "quarantine"]
            )
        )
        self.assertEqual(len(captured_records), 2)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertFalse(any(record.error for record in captured_records))

        # The conflicting stock types are split into their own transfers
        # instead of being mixed onto a single move.
        self.assertEqual(incoming_picking.state, "done")
        self.assertEqual(incoming_picking.move_ids.quantity, 5)
        self.assertEqual(
            incoming_picking.move_ids.location_dest_id,
            self.warehouse.wh_quarantine_stock_loc_id,
        )

        backorder = incoming_picking.backorder_ids
        self.assertEqual(len(backorder), 1)
        self.assertEqual(backorder.state, "done")
        self.assertEqual(backorder.move_ids.quantity, 5)
        self.assertEqual(
            backorder.move_ids.location_dest_id, self.warehouse.wh_qc_stock_loc_id
        )

    def test_reception_stock_type_change_multi_line_picking(self):
        """Each line of a receipt goes to the location of its stock type."""
        incoming_picking = self._make_incoming_picking(
            [(self.product, 10), (self.product_2, 10)]
        )
        self._process_incoming_messages(
            *(
                [
                    self._reception_json(
                        move,
                        10,
                        purchase_order_number=move.purchase_line_id.order_id.name,
                        stock_type=stock_type,
                    )
                ]
                for move, stock_type in zip(
                    incoming_picking.move_ids, ["free", "quality"], strict=False
                )
            )
        )

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        # Each stock type is validated on its own dedicated picking, even
        # though the two moves belong to the same incoming picking.
        self.assertEqual(incoming_picking.state, "done")
        self.assertEqual(
            incoming_picking.move_ids.location_dest_id,
            self.warehouse.wh_qc_stock_loc_id,
        )

        backorder = incoming_picking.backorder_ids
        self.assertEqual(len(backorder), 1)
        self.assertEqual(backorder.state, "done")
        self.assertEqual(
            backorder.move_ids.location_dest_id, self.warehouse.lot_stock_id
        )

    def test_lot_reception_multiple_lots_same_move(self):
        """Several lots received on the same move are all set on its move lines."""
        # One receipt line of a lot-tracked product, fully received through
        # several stock-movement messages, each reporting a different lot
        # (BSALCT-1109).
        incoming_picking = self._make_incoming_picking([(self.product_expiry, 100)])
        move = incoming_picking.move_ids
        captured_records = self._process_incoming_messages(
            *(
                [
                    self._reception_json(
                        move,
                        quantity,
                        purchase_order_number=move.purchase_line_id.order_id.name,
                        uom="PCE",
                        lot=lot,
                        expiry_date=expiry_date,
                    )
                ]
                for quantity, lot, expiry_date in [
                    (52, "LOT-2026-05-D", "2028-12-30"),
                    (48, "LOT-2026-05-E", "2028-12-31"),
                ]
            )
        )
        self.assertEqual(len(captured_records), 2)

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertFalse(any(captured_records.mapped("error")))
        self.assertEqual(incoming_picking.state, "done")
        self.assertEqual(move.quantity, 100)
        lines = move.move_line_ids
        self.assertEqual(len(lines), 2)
        self.assertEqual(
            {(line.lot_id.name, line.quantity) for line in lines},
            {("LOT-2026-05-D", 52), ("LOT-2026-05-E", 48)},
        )
        self.assertEqual(lines.product_id, self.product_expiry)
        for line in lines:
            self.assertEqual(line.lot_id.product_id, self.product_expiry)
        self.assertEqual(
            {
                (quant.lot_id.name, quant.quantity)
                for quant in self.env["stock.quant"].search(
                    [
                        ("product_id", "=", self.product_expiry.id),
                        ("location_id", "=", self.stock_location.id),
                    ]
                )
            },
            {("LOT-2026-05-D", 52), ("LOT-2026-05-E", 48)},
        )

    def test_lot_reception_expired(self):
        """A reception with an expired lot is validated.

        Scenario:
            1. Receive a product with an expiry date of today.
        Expected:
            - The receipt is done, without asking to confirm the expired lot.
            - No error is reported on the message.
        """
        incoming_picking = self._make_incoming_picking([(self.product_expiry, 100)])
        reception_json = self._reception_json(
            incoming_picking.move_ids,
            100,
            expiry_date=fields.Date.to_string(fields.Date.today()),
        )
        captured_record = self._process_incoming_messages([reception_json])

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertFalse(captured_record.error)
        self.assertEqual(incoming_picking.state, "done")
        self.assertTrue(incoming_picking.move_line_ids.lot_id.product_expiry_alert)

    def test_reception_not_validated_error_message(self):
        """A reception whose picking stays open is reported as an error.

        Scenario:
            1. Receive part of a picking, but its validation stops on a wizard.
        Expected:
            - The message gets an error naming the picking left open.
        """
        incoming_picking = self._make_incoming_picking([(self.product, 100)])
        reception_json = self._reception_json(incoming_picking.move_ids, 20)
        captured_record = self._process_incoming_messages([reception_json])

        with (
            patch.object(
                type(self.env["stock.picking"]),
                "button_validate",
                return_value={"type": "ir.actions.act_window"},
            ),
            self.assertLogs(
                "odoo.addons.edi_wms_stock_reception_oca.models."
                "edi_wms_stock_move_content",
                level="WARNING",
            ) as logs,
        ):
            self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        split_picking = incoming_picking.backorder_ids
        self.assertEqual(
            logs.output,
            [
                "WARNING:odoo.addons.edi_wms_stock_reception_oca.models."
                f"edi_wms_stock_move_content:Could not validate picking "
                f"{split_picking.name}"
            ],
        )
        self.assertEqual(split_picking.state, "assigned")
        self.assertEqual(
            captured_record.error,
            f"Picking {split_picking.name} could not be validated.",
        )
        self.assertTrue(captured_record.process_date)

    def _make_exported_batch(self, picking):
        """Return a batch of the picking, flagged as sent to the WMS."""
        batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [Command.set(picking.ids)]}
        )
        batch.action_renumber_lines_positions()
        batch.wms_exported = True
        return batch

    def _receive_on_batch(self, batch, *move_quantities):
        """Report the quantities received on the moves of the batch and process them."""
        self._process_incoming_messages(
            [
                self._reception_json(
                    move,
                    quantity,
                    reference=batch.name,
                    position=move.batch_position,
                )
                for move, quantity in move_quantities
            ]
        )
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

    def test_reception_batch_over_receipt(self):
        """A line received above its demand is validated in full.

        Scenario:
            1. Export a batch holding a receipt of 1000 A and 1000 B.
            2. The WMS reports 1200 A and 500 B against the batch.
        Expected:
            - The received part is done with 1200 A and 500 B.
            - The open receipt keeps only the 500 B left, at its positions.
            - The purchase order shows 1200 A received.
        """
        picking = self._make_incoming_picking(
            [(self.product, 1000), (self.product_2, 1000)]
        )
        batch = self._make_exported_batch(picking)
        move_a, move_b = picking.move_ids
        position_b, batch_position_b = move_b.position, move_b.batch_position
        self._receive_on_batch(batch, (move_a, 1200), (move_b, 500))
        received = picking.backorder_ids
        self.assertEqual(received.state, "done")
        self.assertRecordValues(
            received.move_ids.sorted("position"),
            [
                {"product_id": self.product.id, "quantity": 1200},
                {"product_id": self.product_2.id, "quantity": 500},
            ],
        )
        self.assertRecordValues(
            picking.move_ids,
            [
                {
                    "product_id": self.product_2.id,
                    "product_uom_qty": 500,
                    "quantity": 500,
                    "position": position_b,
                    "batch_position": batch_position_b,
                }
            ],
        )
        self.assertEqual(move_a.purchase_line_id.qty_received, 1200)

    def test_reception_batch_over_receipt_follow_up(self):
        """The rest of a receipt received above demand is still found.

        Scenario:
            1. Export a batch holding a receipt of 1000 A and 1000 B.
            2. The WMS reports 1200 A and 500 B against the batch.
            3. The WMS reports the 500 B left, at the same position.
        Expected:
            - The receipt is done.
            - The purchase order shows 1200 A and 1000 B received.
        """
        picking = self._make_incoming_picking(
            [(self.product, 1000), (self.product_2, 1000)]
        )
        batch = self._make_exported_batch(picking)
        move_a, move_b = picking.move_ids
        self._receive_on_batch(batch, (move_a, 1200), (move_b, 500))
        self._receive_on_batch(batch, (move_b, 500))
        self.assertEqual(picking.state, "done")
        self.assertEqual(move_a.purchase_line_id.qty_received, 1200)
        self.assertEqual(move_b.purchase_line_id.qty_received, 1000)

    def test_reception_full_picking_over_receipt(self):
        """A receipt completed with a line above its demand is validated as is.

        Scenario:
            1. Receive 1200 A and 1000 B on a receipt of 1000 A and 1000 B.
        Expected:
            - The receipt is done with 1200 A and 1000 B, without backorder.
        """
        picking = self._make_incoming_picking(
            [(self.product, 1000), (self.product_2, 1000)]
        )
        move_a, move_b = picking.move_ids
        self._process_incoming_messages(
            [self._reception_json(move_a, 1200), self._reception_json(move_b, 1000)]
        )
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(picking.state, "done")
        self.assertFalse(picking.backorder_ids)
        self.assertRecordValues(
            picking.move_ids, [{"quantity": 1200}, {"quantity": 1000}]
        )

    def test_reception_partial_keeps_responsible(self):
        """The received part of a receipt keeps its responsible.

        Scenario:
            1. Receive part of a receipt that has a responsible.
        Expected:
            - The received part has the same responsible.
        """
        picking = self._make_incoming_picking([(self.product, 100)])
        picking.user_id = self.env.user
        self._process_incoming_messages([self._reception_json(picking.move_ids, 20)])
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(picking.backorder_ids.user_id, self.env.user)

    def test_reception_over_receipt_two_stock_types(self):
        """An over-receipt split across two stock types is booked in full.

        Scenario:
            1. Receive 1000 free and 200 quality on a receipt of 1000.
        Expected:
            - 1000 are done in stock and 200 in quality control.
            - The purchase order shows 1200 received.
        """
        picking = self._make_incoming_picking([(self.product, 1000)])
        move = picking.move_ids
        self._process_incoming_messages(
            [
                self._reception_json(move, 1000),
                self._reception_json(move, 200, stock_type="quality"),
            ]
        )
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        free_part = picking.backorder_ids
        self.assertEqual(free_part.state, "done")
        self.assertRecordValues(
            free_part.move_ids,
            [{"quantity": 1000, "location_dest_id": self.stock_location.id}],
        )
        self.assertEqual(picking.state, "done")
        self.assertRecordValues(
            picking.move_ids,
            [
                {
                    "quantity": 200,
                    "location_dest_id": self.warehouse.wh_qc_stock_loc_id.id,
                }
            ],
        )
        self.assertEqual(move.purchase_line_id.qty_received, 1200)

    def test_reception_cancelled_picking(self):
        """A reception on a cancelled picking does not block the other ones.

        Scenario:
            1. Cancel a picking, and keep another one open.
            2. Receive both pickings in the same run.
        Expected:
            - The open picking is done.
            - The reception on the cancelled picking is processed with an
              error saying that no stock move was found.
        """
        cancelled_picking = self._make_incoming_picking([(self.product, 100)])
        cancelled_picking.action_cancel()
        open_picking = self._make_incoming_picking([(self.product, 100)])
        cancelled_record, open_record = self._process_incoming_messages(
            [self._reception_json(cancelled_picking.move_ids, 100)],
            [self._reception_json(open_picking.move_ids, 100)],
        )

        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertEqual(open_picking.state, "done")
        self.assertFalse(open_record.error)
        self.assertTrue(cancelled_record.process_date)
        self.assertIn("No stock move found", cancelled_record.error)

    def test_reception_failure_keeps_other_pickings(self):
        """A failing reception does not undo the other pickings' receptions.

        Scenario:
            1. Remove the Quarantine Location of the warehouse.
            2. Receive a picking in free stock, and another one in quarantine stock,
               in the same run.
        Expected:
            - The picking received in free stock is done.
            - The other picking stays open, and its reception is processed
              with an error, also posted on the picking.
        """
        self.warehouse.wh_quarantine_stock_loc_id = False
        free_picking = self._make_incoming_picking([(self.product, 100)])
        quarantine_picking = self._make_incoming_picking([(self.product, 100)])
        free_record, quarantine_record = self._process_incoming_messages(
            [self._reception_json(free_picking.move_ids, 100)],
            [
                self._reception_json(
                    quarantine_picking.move_ids, 100, stock_type="quarantine"
                )
            ],
        )

        with self.assertLogs(CONTENT_LOGGER, level="WARNING") as logs:
            self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        error = (
            "Could not receive the quarantine stock of picking "
            f"{quarantine_picking.name}: "
            f"No Quarantine Location is set on warehouse {self.warehouse.display_name}"
        )
        self.assertEqual([log.getMessage() for log in logs.records], [error])
        self.assertEqual(free_picking.state, "done")
        self.assertFalse(free_record.error)
        self.assertEqual(quarantine_picking.state, "assigned")
        self.assertTrue(quarantine_record.process_date)
        self.assertEqual(quarantine_record.error, error)
        self.assertIn(error, quarantine_record.message_ids.mapped("preview"))
        self.assertIn(error, quarantine_picking.message_ids.mapped("preview"))

    def test_reception_failure_keeps_other_stock_types(self):
        """A failing stock type does not undo the other ones of the picking.

        Scenario:
            1. Remove the Quarantine Location of the warehouse.
            2. Receive the first line of a picking in free stock, and the
               second one in quarantine stock, in the same run.
        Expected:
            - The first line is received in a done picking.
            - The second line stays open, and its reception is processed with
              an error.
        """
        self.warehouse.wh_quarantine_stock_loc_id = False
        incoming_picking = self._make_incoming_picking(
            [(self.product, 10), (self.product_2, 10)]
        )
        free_move, quarantine_move = incoming_picking.move_ids
        free_record, quarantine_record = self._process_incoming_messages(
            [self._reception_json(free_move, 10)],
            [self._reception_json(quarantine_move, 10, stock_type="quarantine")],
        )

        with self.assertLogs(CONTENT_LOGGER, level="WARNING") as logs:
            self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertEqual(
            [log.getMessage() for log in logs.records],
            [
                "Could not receive the quarantine stock of picking "
                f"{incoming_picking.name}: No Quarantine Location is set on "
                f"warehouse {self.warehouse.display_name}"
            ],
        )
        received = incoming_picking.backorder_ids
        self.assertEqual(received.state, "done")
        self.assertEqual(received.move_ids.product_id, self.product)
        self.assertFalse(free_record.error)
        self.assertEqual(incoming_picking.state, "assigned")
        self.assertEqual(incoming_picking.move_ids.product_id, self.product_2)
        self.assertEqual(
            quarantine_record.error,
            "Could not receive the quarantine stock of picking "
            f"{incoming_picking.name}: "
            f"No Quarantine Location is set on warehouse {self.warehouse.display_name}",
        )
