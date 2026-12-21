# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging
from collections import defaultdict

from odoo import models
from odoo.fields import Command
from odoo.osv import expression
from odoo.tools import float_compare, float_is_zero

_logger = logging.getLogger(__name__)


class EdiWmsStockMoveContent(models.Model):
    _inherit = "edi.wms.stock.move.content"

    def _edi_wms_movement_operations(self):
        # OVERRIDE: the receptions come first, then the cancelations (a move
        # partly received in the same run is cancelled only once the received
        # quantity is validated).
        return ["receptions", "cancelations", *super()._edi_wms_movement_operations()]

    def _edi_wms_process_operation(self, operation, to_process, data):
        # OVERRIDE: process the receptions and the cancelations.
        if operation == "receptions":
            for picking_id, receptions in to_process.items():
                picking = self.env["stock.picking"].browse(picking_id)
                self._process_receptions(picking, receptions)
        elif operation == "cancelations":
            self._process_cancelations(to_process, data["receptions"])
        else:
            return super()._edi_wms_process_operation(operation, to_process, data)

    def _edi_wms_data_to_process_template(self):
        """Return the empty data to process.

        Adds to the data of ``edi_wms_stock_movement_oca``:
          - receptions: Dictionary with picking ids as keys, grouping the
            receptions to handle on that picking by stock type then by move
            id, each holding a list of matching record ids.
          - cancelations: Dictionary with move ids as keys, having a list of
            record ids as value. They come after the receptions, so that a
            move partly received in the same run is cancelled only once the
            received quantity is validated.
        """
        res = super()._edi_wms_data_to_process_template()
        res["receptions"] = {}
        res["cancelations"] = defaultdict(list)
        return res

    def _edi_wms_sort_movement(self, res, move_type):
        # OVERRIDE: sort the receptions and the cancelations.
        if move_type not in ("reception", "cancelation"):
            return super()._edi_wms_sort_movement(res, move_type)
        move = self._find_incoming_moves()
        if not move:
            res["error"]["no_move_found"].append(self.id)
        elif len(move) > 1:
            res["error"]["multiple_moves_found"].append(self.id)
        elif move_type == "reception":
            # We want to group by stock.type then by move, so the
            # destination location can be resolved once per stock
            # type and applied to every move reported under it.
            receptions = res["receptions"].setdefault(
                move.picking_id.id, defaultdict(lambda: defaultdict(list))
            )
            receptions[self.content.get("stock_type")][move.id].append(self.id)
        else:
            # A cancelation closes whatever is still open on the move,
            # so there is neither a stock type nor a quantity to use.
            res["cancelations"][move.id].append(self.id)
        return True

    def _process_cancelations(self, cancelations, receptions):
        """Cancel the moves the WMS will not receive anything more on.

        :param cancelations: dictionary with the ids of the moves to cancel as
            keys, and the ids of the records reporting it as values.
        :param receptions: the receptions processed in the same run, as
            prepared by ``_prepare_data_to_process``.
        """
        # Cancelling a move whose reception failed would lose what the WMS
        # received: it has to be booked first.
        failed_move_ids = {
            move_id
            for stock_types in receptions.values()
            for move_ids in stock_types.values()
            for move_id, ids in move_ids.items()
            if any(self.browse(ids).mapped("error"))
        }
        for move_id, incoming_ids in cancelations.items():
            move = self.env["stock.move"].browse(move_id)
            if move.state == "cancel":
                continue
            if move_id in failed_move_ids:
                self.browse(incoming_ids).error = self.env._(
                    "Position %(position)s of %(reference)s is not cancelled, as "
                    "its reception failed.",
                    position=move.position,
                    reference=move.picking_id.name,
                )
                continue
            if move.state == "done":
                self.browse(incoming_ids).error = self.env._(
                    "Position %(position)s of %(reference)s is already received "
                    "and cannot be cancelled.",
                    position=move.position,
                    reference=move.picking_id.name,
                )
                continue
            picking = move.picking_id
            _logger.debug(
                "Cancelling position %s of picking %s", move.position, picking.name
            )
            with self.browse(incoming_ids)._isolated(
                self.env._(
                    "Could not cancel position %(position)s of picking %(picking)s",
                    position=move.position,
                    picking=picking.name,
                ),
                picking=picking,
            ):
                self._cancel_move(move)

    def _cancel_move(self, move):
        """Cancel the move on the WMS request and say so on its transfer."""
        # A picking left without any open move gets cancelled, which the lock
        # of the sent records would refuse.
        move.with_context(
            edi_lock_output_bypass=True, **self._edi_wms_cancel_move_context(move)
        )._action_cancel()
        move.picking_id.message_post(
            body=self.env._(
                "Position %(position)s (%(product)s) cancelled by the WMS.",
                position=move.position,
                product=move.product_id.display_name,
            )
        )

    def _edi_wms_cancel_move_context(self, move):
        """Return the context to cancel the move with.

        Empty by default: the modules that need the cancelled transfers kept
        elsewhere (e.g. in their batch) extend it.
        """
        return {}

    def _process_receptions(self, picking, receptions):
        """Validate the receptions of ``picking``.

        :param receptions: dictionary with stock types as keys, grouping the
            ids of the records reporting them by received move id.
        """
        _logger.debug(
            "Processing receptions of %s stock types for picking %s",
            len(receptions),
            picking.name,
        )
        # Quantity of each move still to be received under the stock types not
        # processed yet.
        qty_pending = defaultdict(float)
        for move_ids in receptions.values():
            for move_id, incoming_ids in move_ids.items():
                for incoming in self.browse(incoming_ids):
                    qty_pending[move_id] += incoming.content.get("quantity")
        for stock_type, move_ids in receptions.items():
            incoming_ids = [
                incoming_id for ids in move_ids.values() for incoming_id in ids
            ]
            # Outside of the savepoint, as a rollback would not restore it
            for move_id, ids in move_ids.items():
                qty_pending[move_id] -= sum(
                    incoming.content.get("quantity") for incoming in self.browse(ids)
                )
            with self.browse(incoming_ids)._isolated(
                self.env._(
                    "Could not receive the %(stock_type)s stock of picking %(picking)s",
                    stock_type=stock_type,
                    picking=picking.name,
                ),
                picking=picking,
            ):
                self._process_stock_type_receptions(
                    picking, stock_type, move_ids, qty_pending
                )

    def _process_stock_type_receptions(
        self, picking, stock_type, move_ids, qty_pending
    ):
        """Validate the receptions of one stock type of ``picking``.

        :param move_ids: dictionary with the ids of the received moves as keys,
            and the ids of the records reporting them as values.
        :param qty_pending: dictionary with the quantity of each move still to
            be received under the stock types processed after this one.
        """
        # Lower the quantities left on the moves to check whether this stock
        # type completes the picking, then roll them back: the picking is
        # only split when something stays open on it.
        create_backorder = True
        with self.env.cr.savepoint() as sp:
            for move_id, incoming_ids in move_ids.items():
                move = self.env["stock.move"].browse(move_id)
                qty_moved = 0
                for incoming in self.browse(incoming_ids):
                    qty_moved += incoming.content.get("quantity")
                # What stays open. A line received above its demand leaves
                # nothing behind, unless a later stock type still has to find
                # it: then keep that quantity open, and this received part goes
                # above its demand instead.
                remainder = move.quantity - qty_moved
                if (
                    float_compare(
                        qty_pending[move_id],
                        0,
                        precision_rounding=move.product_uom.rounding,
                    )
                    > 0
                ):
                    remainder = max(
                        remainder,
                        min(
                            qty_pending[move_id],
                            move.quantity - move.product_uom.rounding,
                        ),
                    )
                move.quantity = max(remainder, 0)

            if all(
                float_is_zero(
                    mv.quantity,
                    precision_rounding=mv.product_uom.rounding,
                )
                for mv in picking.move_ids
            ):
                _logger.debug(
                    "All remaining quantities of picking %s are being processed",
                    picking.name,
                )
                create_backorder = False
                sp.close(rollback=True)

        # Create backorder
        if create_backorder:
            backorders_before = picking.backorder_ids
            picking.action_split_transfer()
            picking_to_validate = picking.backorder_ids - backorders_before
            # Core clears the responsible of a backorder, but this one is the
            # received part of the same receipt.
            picking_to_validate.user_id = picking.user_id
            _logger.debug(
                "Processing quantities from picking %s are split into picking %s "
                "for validation",
                picking.name,
                picking_to_validate.name,
            )
        else:
            picking_to_validate = picking

        picking_to_validate.location_dest_id = self._get_location(
            picking_to_validate.picking_type_id.warehouse_id, stock_type
        )

        # Set lots on move lines
        all_incomings = self.browse()
        for incoming_ids in move_ids.values():
            incomings = self.browse(incoming_ids)
            all_incomings |= incomings
            move_to_validate = incomings[:1]._find_incoming_moves(
                force_reference=picking_to_validate.name
            )
            # The reserved quantity stops at the demand: book what was
            # received, even above it.
            move_to_validate.quantity = sum(
                incoming.content.get("quantity") for incoming in incomings
            )
            self._set_move_lots(move_to_validate, incomings)

        # The goods are already booked at the WMS: no confirmation wizard may
        # stop the validation.
        picking_to_validate.with_context(
            **self._edi_wms_validate_picking_context()
        ).button_validate()
        # Validation may still stop on a wizard, which nobody sees in a
        # cron. Report it on the messages instead of failing silently.
        if picking_to_validate.state != "done":
            _logger.warning("Could not validate picking %s", picking_to_validate.name)
            all_incomings.error = self.env._(
                "Picking %(picking)s could not be validated.",
                picking=picking_to_validate.name,
            )

    def _edi_wms_validate_picking_context(self):
        """Return the context to validate the received picking with.

        Empty by default: the modules adding a confirmation wizard the
        validation must skip (e.g. expired lots) extend it.
        """
        return {}

    def _edi_wms_reported_lot_name(self):
        """Return the name of the lot reported by the WMS, if any."""
        self.ensure_one()
        return self.content.get("lot")

    def _edi_wms_prepare_move_line_lot_values(self):
        """Return the values to set on the move line for the reported lot.

        :return: the values, empty when the WMS reports no lot
        """
        self.ensure_one()
        lot_name = self._edi_wms_reported_lot_name()
        if not lot_name:
            return {}
        return {"lot_name": lot_name, "quantity": self.content.get("quantity")}

    def _set_move_lots(self, move, incomings):
        """Set the lots reported by the WMS on the move lines."""
        for incoming in incomings:
            sml_values = incoming._edi_wms_prepare_move_line_lot_values()
            if not sml_values:
                continue

            no_lot_line = move.move_line_ids.filtered(lambda sml: not sml.lot_name)
            if no_lot_line:
                no_lot_line.write(sml_values)
            else:
                # Creating a line from the move's one2many does not derive the
                # product from the move, so start from the move's own line
                # values (product, uom, locations) before adding the lot.
                move.write(
                    {
                        "move_line_ids": [
                            Command.create(
                                {**move._prepare_move_line_vals(), **sml_values}
                            )
                        ]
                    }
                )

    def _process_errors(self, errors):
        # OVERRIDE: say which move was not found.
        if no_move_found := errors.pop("no_move_found", None):
            for record in self.browse(no_move_found):
                content = record.content
                record.error = self.env._(
                    "No stock move found for reference %(reference)s, "
                    "position %(position)s, product %(product)s.",
                    reference=content.get("reference"),
                    position=content.get("position"),
                    product=content.get("product"),
                )
        return super()._process_errors(errors)

    def _find_incoming_moves(self, force_reference=None):
        """Find the receipt moves a reported line is about.

        The reference is the name of a receipt.

        :param force_reference: look for this reference instead of the one of
            the content
        :return: the moves found, none or more than one when it is ambiguous
        """
        reference = force_reference or self.content.get("reference")

        pick_domain = self._edi_wms_incoming_picking_domain(reference)
        if pick_domain:
            move_domain = expression.AND(
                [
                    pick_domain,
                    [
                        ("product_id.default_code", "=", self.content.get("product")),
                    ],
                ]
            )
            purchase_order_number = self._get_content_purchase_order_number()
            if purchase_order_number:
                move_domain = expression.AND(
                    [
                        move_domain,
                        [
                            (
                                "purchase_line_id.order_id.name",
                                "=",
                                purchase_order_number,
                            )
                        ],
                    ]
                )
        else:
            move_domain = expression.FALSE_DOMAIN
        # The received part of a split keeps the positions of the open moves
        # it came from, so look for open moves first. Only a cancelation can
        # be about a closed move, which it handles on its own.
        move = self._search_incoming_move(
            expression.AND([move_domain, [("state", "not in", ("done", "cancel"))]])
        )
        if not move and self.content.get("movement_type") == "cancelation":
            move = self._search_incoming_move(move_domain)
        return move

    def _edi_wms_incoming_picking_domain(self, reference):
        """Return the domain of the moves of the receipts named ``reference``.

        :return: the domain, ``False`` when no receipt matches the reference
        """
        picking = self.env["stock.picking"].search([("name", "=", reference)])
        if picking:
            return [("picking_id", "in", picking.ids)]
        return False

    def _get_content_purchase_order_number(self):
        """Return the purchase order number of the content, if any.

        WMS integrations override it when their WMS sends a placeholder for
        a missing purchase order number.
        """
        return self.content.get("purchase_order_number")

    def _search_incoming_move(self, move_domain):
        """Search the move of the reported position among the ones of the domain."""
        return self.env["stock.move"].search(
            expression.AND(
                [
                    move_domain,
                    [("position", "=", self.content.get("position"))],
                ]
            )
        )
