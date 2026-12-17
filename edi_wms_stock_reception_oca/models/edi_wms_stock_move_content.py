# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging
from collections import defaultdict
from contextlib import contextmanager

from psycopg2 import OperationalError

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain
from odoo.tools import float_is_zero

_logger = logging.getLogger(__name__)


class EdiWmsStockMoveContent(models.Model):
    _name = "edi.wms.stock.move.content"
    _description = "Content from incoming EDI WMS stock move requests"
    _inherit = ["mail.thread"]
    _rec_name = "name"
    _rec_names_search = ["name"]  # Already includes content ref and Exc Rec identifier

    name = fields.Char(compute="_compute_name", store=True, index=True)
    exchange_record_id = fields.Many2one(
        "edi.exchange.record",
        required=True,
        ondelete="cascade",
        help="The exchange record of the WMS message reporting this line.",
    )
    content = fields.Json(
        help="The line reported by the WMS, as JSON (keys in the usage section)."
    )
    process_date = fields.Datetime(
        help="When the line was processed, with or without error. A line is "
        "processed once: one with an error is processed again only after "
        "*EDI Reset to Process*, as processing a line that worked twice would "
        "apply it twice.",
    )
    error = fields.Char(help="Why the line could not be processed.")
    content_ref = fields.Char(
        compute="_compute_content_ref",
        store=True,
        tracking=True,
        help="The reference of the line, to find the records it is about.",
    )

    @api.depends("exchange_record_id.identifier", "content_ref")
    def _compute_name(self):
        """Name the record after the reference of its line and the exchange."""
        for rec in self:
            name = []
            if rec.id:  # Ignore virtual records until saved
                if ref := rec.content_ref:
                    name.append(ref)
                name.append(rec.exchange_record_id.identifier or "")
            rec.name = " - ".join(name)

    @api.depends("content")
    def _compute_content_ref(self):
        """Read the reference of the line from its content."""
        for rec in self:
            ref = ""
            if rec.id:  # Ignore virtual records until saved
                try:
                    # May raise error if the value cannot be deserialized properly
                    content = rec.content
                except Exception as exc:
                    _logger.warning(f"Could not deserialize ``{rec}.content``:\n{exc}")
                else:
                    if isinstance(content, dict):
                        ref = content.get("reference") or ""
                    else:
                        _logger.warning(
                            "Unexpected ``%s.content`` type: %s",
                            rec,
                            type(content).__name__,
                        )
            rec.content_ref = ref

    @api.model
    def _edi_wms_cron_process_incoming_move(self, domain=None, limit=100):
        """Process the stock movements reported by the WMS, not processed yet.

        Receptions, cancelations, corrections and internal moves are processed
        in this order, each one in its own savepoint.

        :param domain: optional domain to restrict the lines to process
        :param limit: the number of lines to process in a run
        """
        unprocessed_domain = [("process_date", "=", False)]
        if domain is not None:
            unprocessed_domain = Domain.AND([unprocessed_domain, domain])

        unprocessed = self.search(unprocessed_domain, limit=limit)
        if not unprocessed:
            _logger.info("No incoming movement content to process")
        else:
            _logger.info(
                "Found %d incoming movement content to process", len(unprocessed)
            )

        data_to_process = unprocessed._prepare_data_to_process()

        # Each reception stock type, cancelation, correction and internal
        # transfer is processed on its own: a failing one is reported on its
        # records, and must neither undo the others nor stop the cron.
        for operation, to_process in data_to_process.items():
            if operation == "receptions":
                _logger.debug("Processing receptions")
                for picking_id, receptions in to_process.items():
                    picking = self.env["stock.picking"].browse(picking_id)
                    self._process_receptions(picking, receptions)
            elif operation == "cancelations":
                _logger.debug("Processing cancelations")
                self._process_cancelations(to_process, data_to_process["receptions"])
            elif operation == "corrections":
                _logger.debug("Processing stock corrections")
                self._process_corrections(to_process)
            elif operation == "internals":
                _logger.debug("Processing internal moves")
                self._process_internal_moves(to_process)
            elif operation == "error":
                _logger.debug("Marking errors")
                self._process_errors(to_process)

        unprocessed.write({"process_date": fields.Datetime.now()})
        # Commit the batch, and let the cron run again while messages are left
        self.env["ir.cron"]._commit_progress(
            len(unprocessed), remaining=self.search_count(unprocessed_domain)
        )

    def _prepare_data_to_process(self):
        """Sort the records in ``self`` for processing.

        Processable data is structured in a dict as follows:
          - receptions: Dictionary with picking ids as keys, grouping the
            receptions to handle on that picking by stock type then by move
            id, each holding a list of matching record ids.
          - cancelations: Dictionary with move ids as keys, having a list of
            record ids as value. They come after the receptions, so that a
            move partly received in the same run is cancelled only once the
            received quantity is validated.
          - corrections: List of records ids.
          - internals: Dictionary with a (from, to) tuple of stock type having
            a list of records ids.
          - error: Dictionary with reasons as keys, and a list of record ids as value.
        """
        res = {
            "receptions": {},
            "cancelations": defaultdict(list),
            "corrections": [],
            "internals": {},
            "error": defaultdict(list),
        }
        for incoming in self:
            content = incoming.content
            move_type = content.get("movement_type")
            if move_type in ["reception", "cancelation"]:
                move = incoming._find_incoming_moves()
                if not move:
                    res["error"]["no_move_found"].append(incoming.id)
                    continue
                elif len(move) > 1:
                    res["error"]["multiple_moves_found"].append(incoming.id)
                    continue
                if move_type == "reception":
                    # We want to group by stock.type then by move, so the
                    # destination location can be resolved once per stock
                    # type and applied to every move reported under it.
                    receptions = res["receptions"].setdefault(
                        move.picking_id.id, defaultdict(lambda: defaultdict(list))
                    )
                    receptions[content.get("stock_type")][move.id].append(incoming.id)
                else:
                    # A cancelation closes whatever is still open on the move,
                    # so there is neither a stock type nor a quantity to use.
                    res["cancelations"][move.id].append(incoming.id)

            elif move_type == "correction":
                res["corrections"].append(incoming.id)
            elif move_type == "internal":
                from_stock_type = incoming.content.get("old_stock_type")
                to_stock_type = incoming.content.get("stock_type")
                type_list = res["internals"].setdefault(
                    (from_stock_type, to_stock_type), []
                )
                type_list.append(incoming.id)
            else:
                res["error"]["unrecognized_move_type"].append(incoming.id)
        return res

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
        # A picking left without any open move gets cancelled, and stays
        # in its batch as both were exported to the WMS.
        move.with_context(
            edi_lock_output_bypass=True,
            **move.picking_id._edi_wms_keep_batch_context(),
        )._action_cancel()
        move.picking_id.message_post(
            body=self.env._(
                "Position %(position)s (%(product)s) cancelled by the WMS.",
                position=move.position,
                product=move.product_id.display_name,
            )
        )

    @contextmanager
    def _isolated(self, error, picking=None):
        """Run the block in a savepoint, reporting its failure on ``self``.

        On failure, only the changes of the block are rolled back, and the
        error is not raised further. It is logged and written on the records
        in ``self``, and posted on their chatter and on ``picking``, if given.

        Operational database errors (concurrency, timeouts, lost connection)
        are raised as is, so that the whole cron run is retried later instead.

        :param error: the message reported on failure, completed with the
            exception message.
        """
        try:
            with self.env.cr.savepoint():
                yield
        except OperationalError:
            raise
        except Exception as exc:
            message = f"{error}: {str(exc) or type(exc).__name__}"
            # The traceback only helps for unexpected errors
            _logger.warning("%s", message, exc_info=not isinstance(exc, UserError))
            self.error = message
            for record in self:
                record.message_post(body=message)
            if picking:
                picking.message_post(body=message)

    def action_reset_to_process(self):
        """Send the records with an error back to the processing queue."""
        # Processing again a message that succeeded would apply it twice
        self.filtered("error").write({"process_date": False, "error": False})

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
                if move.product_uom.compare(qty_pending[move_id], 0) > 0:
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

        # The goods are already booked at the WMS: accept expired lots
        # instead of stopping on product_expiry's confirmation wizard.
        picking_to_validate.with_context(skip_expired=True).button_validate()
        # Validation may still stop on a wizard, which nobody sees in a
        # cron. Report it on the messages instead of failing silently.
        if picking_to_validate.state != "done":
            _logger.warning("Could not validate picking %s", picking_to_validate.name)
            all_incomings.error = self.env._(
                "Picking %(picking)s could not be validated.",
                picking=picking_to_validate.name,
            )

    def _set_move_lots(self, move, incomings):
        """Set the lots and expiry dates reported by the WMS on the move lines."""
        for incoming in incomings:
            if not incoming.content.get("lot") and not incoming.content.get(
                "expiry_date"
            ):
                continue

            expiry_date = incoming.content.get("expiry_date")
            sml_values = {
                "lot_name": incoming.content.get("lot") or expiry_date,
                "quantity": incoming.content.get("quantity"),
            }
            if expiry_date:
                sml_values["expiration_date"] = expiry_date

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

    def _process_corrections(self, corrections):
        """Apply the inventory corrections, each one in its own savepoint."""
        for correction in self.browse(corrections):
            with correction._isolated(
                self.env._(
                    "Could not process the correction of product %(product)s",
                    product=correction.content.get("product"),
                )
            ):
                correction._process_correction()

    def _process_correction(self):
        """Correct the inventory of the product by the reported quantity.

        The correction is relative: the quantity is added to the one in stock
        in the location of the stock type.
        """
        self.ensure_one()
        content = self.content
        product = self.env["product.product"].search(
            [("default_code", "=", content.get("product"))]
        )
        if not product:
            self.write({"error": "no_product_found"})
            return
        location = self._get_location(
            self.exchange_record_id.backend_id.warehouse_id,
            content.get("stock_type"),
        )
        quant_domain = [
            ("product_id", "=", product.id),
            ("location_id", "=", location.id),
            # The WMS reports no package nor owner: stock in a package or
            # owned by someone else must not absorb the correction.
            ("package_id", "=", False),
            ("owner_id", "=", False),
        ]
        lot_name = content.get("lot")
        expiry_date = content.get("expiry_date")
        if lot_name or expiry_date:
            lot_domain = [
                ("product_id", "=", product.id),
                "|",
                ("name", "=", lot_name),
                ("name", "=", expiry_date),
            ]
            lot = self.env["stock.lot"].search(lot_domain)
            # Only the quant of that very lot: a quant without lot of the
            # same product (e.g. stock imported before lots were tracked)
            # must not absorb the correction. Matches nothing when the lot
            # does not exist yet, so the lot and its quant get created.
            quant_domain = Domain.AND([quant_domain, [("lot_id", "in", lot.ids)]])
        quants = (
            self.env["stock.quant"]
            .with_context(inventory_mode=True)
            .search(quant_domain)
        )
        # Concurrent stock operations can leave several quants for the same
        # product, location and lot until Odoo merges them. Merge them now,
        # and correct a single one in case that fails: the correction is
        # relative, so any of them gives the right total.
        if len(quants) > 1:
            quants._merge_quants()
        quant = quants.exists()[:1]
        if quant:
            _logger.debug("Updating quant %s with new inventory quantity", quant.id)
            quant.write(
                {"inventory_quantity": quant.quantity + content.get("quantity")}
            )
        else:
            create_vals = {
                "product_id": product.id,
                "location_id": location.id,
                "inventory_quantity": content.get("quantity"),
            }
            if lot_name or expiry_date:
                if not lot:
                    lot_vals = {
                        "product_id": product.id,
                        "name": lot_name or expiry_date,
                    }
                    if expiry_date:
                        lot_vals["expiration_date"] = expiry_date
                    lot = self.env["stock.lot"].create(lot_vals)
                create_vals["lot_id"] = lot.id

            quant = (
                self.env["stock.quant"]
                .with_context(inventory_mode=True)
                .create(create_vals)
            )
            _logger.debug("Creating quant %s with new inventory quantity", quant.id)
        quant._apply_inventory()

    def _process_internal_moves(self, internals):
        """Process the internal moves, one savepoint per pair of stock types."""
        for (from_stock_type, to_stock_type), to_move_ids in internals.items():
            to_moves = self.browse(to_move_ids)
            with to_moves._isolated(
                self.env._(
                    "Could not process the internal moves from %(from_type)s "
                    "to %(to_type)s",
                    from_type=from_stock_type,
                    to_type=to_stock_type,
                )
            ):
                to_moves._process_internal_move_pair(from_stock_type, to_stock_type)

    def _process_internal_move_pair(self, from_stock_type, to_stock_type):
        """Move the products of the records in ``self`` between two stock types."""
        warehouse = self[:1].exchange_record_id.backend_id.warehouse_id
        internal_type = warehouse.int_type_id
        from_location = self._get_location(warehouse, from_stock_type)
        to_location = self._get_location(warehouse, to_stock_type)
        moves_creation_vals = []
        for to_move in self:
            product = self.env["product.product"].search(
                [("default_code", "=", to_move.content.get("product"))]
            )
            if not product:
                to_move.write({"error": "no_product_found"})
                continue
            moves_creation_vals.append(
                (
                    to_move,
                    {
                        "product_id": product.id,
                        "product_uom_qty": to_move.content.get("quantity"),
                        "quantity": to_move.content.get("quantity"),
                        "location_id": from_location.id,
                        "location_dest_id": to_location.id,
                        "picked": True,
                    },
                )
            )
        if not moves_creation_vals:
            return
        picking_vals = {
            "picking_type_id": internal_type.id,
            "location_id": from_location.id,
            "location_dest_id": to_location.id,
        }
        # Validate all moves of the stock types pair together, and only
        # when this fails (e.g. a lot tracked product without any lot
        # available to move), retry them one by one so a single faulty
        # move does not prevent the others from being processed.
        exc = self._try_validate_internal_picking(
            picking_vals, [vals for __, vals in moves_creation_vals]
        )
        if exc is None:
            return
        _logger.info(
            "Internal transfer from %s to %s failed (%s), "
            "processing its moves one by one",
            from_stock_type,
            to_stock_type,
            exc,
        )
        for to_move, vals in moves_creation_vals:
            with to_move._isolated(
                self.env._(
                    "Internal move of product %(product)s could not be processed",
                    product=to_move.content.get("product"),
                )
            ):
                self._validate_internal_picking(picking_vals, [vals])

    def _try_validate_internal_picking(self, picking_vals, moves_creation_vals):
        """Validate an internal picking, rolling it back if it fails.

        Return the ``UserError`` raised by the validation, or ``None`` on
        success. Only database changes are rolled back: as a failing group of
        moves is validated a second time one by one, ``_action_done`` must not
        trigger side effects outside the database (e.g. sending a message to
        an external system) for internal pickings.
        """
        try:
            with self.env.cr.savepoint():
                self._validate_internal_picking(picking_vals, moves_creation_vals)
        except UserError as exc:
            return exc
        return None

    def _validate_internal_picking(self, picking_vals, moves_creation_vals):
        """Create the internal transfer of the stock types and validate it."""
        picking = self.env["stock.picking"].create(
            {
                **picking_vals,
                "move_ids": [Command.create(vals) for vals in moves_creation_vals],
            }
        )
        _logger.debug(
            "Creating picking %s to process internal transfer from %s to %s",
            picking.name,
            picking.location_id.display_name,
            picking.location_dest_id.display_name,
        )
        picking._action_done()

    def _process_errors(self, errors):
        """Write on the records the reason why they cannot be processed."""
        for reason, error_ids in errors.items():
            records = self.browse(error_ids)
            if reason == "no_move_found":
                for record in records:
                    content = record.content
                    record.error = self.env._(
                        "No stock move found for reference %(reference)s, "
                        "position %(position)s, product %(product)s.",
                        reference=content.get("reference"),
                        position=content.get("position"),
                        product=content.get("product"),
                    )
            else:
                records.write({"error": reason})

    def _find_incoming_moves(self, force_reference=None):
        """Find the receipt moves a reported line is about.

        The reference is the name of a receipt or of its batch.

        :param force_reference: look for this reference instead of the one of
            the content
        :return: the moves found, none or more than one when it is ambiguous
        """
        reference = force_reference or self.content.get("reference")

        pick_domain = False
        picking = self.env["stock.picking"].search([("name", "=", reference)])
        if picking:
            pick_domain = [("picking_id", "in", picking.ids)]
        else:
            batch_picking = self.env["stock.picking.batch"].search(
                [("name", "=", reference)]
            )
            if batch_picking:
                pick_domain = [("picking_id", "in", batch_picking.picking_ids.ids)]
        if pick_domain:
            move_domain = Domain.AND(
                [
                    pick_domain,
                    [
                        ("product_id.default_code", "=", self.content.get("product")),
                    ],
                ]
            )
            purchase_order_number = self._get_content_purchase_order_number()
            if purchase_order_number:
                move_domain = Domain.AND(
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
            move_domain = Domain.FALSE
        # The received part of a split keeps the positions of the open moves
        # it came from, so look for open moves first. Only a cancelation can
        # be about a closed move, which it handles on its own.
        move = self._search_incoming_move(
            Domain.AND([move_domain, [("state", "not in", ("done", "cancel"))]])
        )
        if not move and self.content.get("movement_type") == "cancelation":
            move = self._search_incoming_move(move_domain)
        return move

    def _get_content_purchase_order_number(self):
        """Return the purchase order number of the content, if any.

        WMS integrations override it when their WMS sends a placeholder for
        a missing purchase order number.
        """
        return self.content.get("purchase_order_number")

    def _search_incoming_move(self, move_domain):
        """Search the move of the reported position among the ones of the domain."""
        # Search on position first and fall back on batch_position if that
        # does not yield exactly one match. Position is numbered
        # independently per picking, so two moves from different pickings
        # of the same batch can share the same position; batch_position
        # (unique across the whole batch) is what disambiguates them.
        move = self.env["stock.move"].search(
            Domain.AND(
                [
                    move_domain,
                    [("position", "=", self.content.get("position"))],
                ]
            )
        )
        if len(move) != 1:
            move = self.env["stock.move"].search(
                Domain.AND(
                    [
                        move_domain,
                        [("batch_position", "=", self.content.get("position"))],
                    ]
                )
            )
        return move

    def _get_location(self, warehouse, stock_type):
        """Return the location of the stock type in the warehouse.

        A stock type of the warehouse without location raises an error.
        """
        return warehouse._get_location_by_stock_type(stock_type, required=True)
