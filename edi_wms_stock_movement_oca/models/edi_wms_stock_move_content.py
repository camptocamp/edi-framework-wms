# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging
from collections import defaultdict
from contextlib import contextmanager

from psycopg2 import OperationalError

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.osv import expression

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

        The movements are processed by operation, in the order given by
        ``_edi_wms_movement_operations()``, each one in its own savepoint.

        :param domain: optional domain to restrict the lines to process
        :param limit: the number of lines to process in a run
        """
        unprocessed_domain = [("process_date", "=", False)]
        if domain is not None:
            unprocessed_domain = expression.AND([unprocessed_domain, domain])

        unprocessed = self.search(unprocessed_domain, limit=limit)
        if not unprocessed:
            _logger.info("No incoming movement content to process")
        else:
            _logger.info(
                "Found %d incoming movement content to process", len(unprocessed)
            )

        data_to_process = unprocessed._prepare_data_to_process()

        # Each correction and internal transfer (and what the modules extending
        # this one add) is processed on its own: a failing one is reported on
        # its records, and must neither undo the others nor stop the cron.
        for operation in self._edi_wms_movement_operations():
            if data_to_process.get(operation):
                _logger.debug("Processing %s", operation)
                self._edi_wms_process_operation(
                    operation, data_to_process[operation], data_to_process
                )
        if data_to_process["error"]:
            _logger.debug("Marking errors")
            self._process_errors(data_to_process["error"])

        unprocessed.write({"process_date": fields.Datetime.now()})
        # Report the progress, and let the cron run again while messages are left
        self.env["ir.cron"]._notify_progress(
            done=len(unprocessed), remaining=self.search_count(unprocessed_domain)
        )

    def _edi_wms_movement_operations(self):
        """Return the operations to process, in the order of their processing.

        An operation is a key of the data prepared by
        ``_prepare_data_to_process()``. Modules adding a type of movement
        extend the list, the order matters: what depends on another operation
        comes after it.
        """
        return ["corrections", "internals"]

    def _edi_wms_process_operation(self, operation, to_process, data):
        """Process the data prepared for an operation.

        :param operation: one of ``_edi_wms_movement_operations()``
        :param to_process: the data prepared for the operation
        :param data: all the data prepared by ``_prepare_data_to_process()``
        """
        if operation == "corrections":
            self._process_corrections(to_process)
        elif operation == "internals":
            self._process_internal_moves(to_process)

    def _edi_wms_data_to_process_template(self):
        """Return the empty data to process, with a key per operation.

        The data to process is structured in a dict as follows:
          - corrections: List of records ids.
          - internals: Dictionary with a (from, to) tuple of stock type having
            a list of records ids.
          - error: Dictionary with reasons as keys, and a list of record ids as value.

        Modules adding a type of movement add their own keys.
        """
        return {
            "corrections": [],
            "internals": {},
            "error": defaultdict(list),
        }

    def _prepare_data_to_process(self):
        """Sort the records in ``self`` for processing."""
        res = self._edi_wms_data_to_process_template()
        for incoming in self:
            move_type = incoming.content.get("movement_type")
            if not incoming._edi_wms_sort_movement(res, move_type):
                res["error"]["unrecognized_move_type"].append(incoming.id)
        return res

    def _edi_wms_sort_movement(self, res, move_type):
        """Add the record to the data to process, according to its movement type.

        :param res: the data prepared by ``_prepare_data_to_process()``
        :param move_type: the ``movement_type`` of the content
        :return: whether the movement type is known
        """
        self.ensure_one()
        if move_type == "correction":
            res["corrections"].append(self.id)
        elif move_type == "internal":
            from_stock_type = self.content.get("old_stock_type")
            to_stock_type = self.content.get("stock_type")
            res["internals"].setdefault((from_stock_type, to_stock_type), []).append(
                self.id
            )
        else:
            return False
        return True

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
        lot_names = self._edi_wms_lot_names()
        if lot_names:
            lot = self.env["stock.lot"].search(
                [("product_id", "=", product.id), ("name", "in", lot_names)]
            )
            # Only the quant of that very lot: a quant without lot of the
            # same product (e.g. stock imported before lots were tracked)
            # must not absorb the correction. Matches nothing when the lot
            # does not exist yet, so the lot and its quant get created.
            quant_domain = expression.AND([quant_domain, [("lot_id", "in", lot.ids)]])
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
            if lot_names:
                if not lot:
                    lot = self.env["stock.lot"].create(
                        self._edi_wms_prepare_lot_values(product, lot_names[0])
                    )
                create_vals["lot_id"] = lot.id

            quant = (
                self.env["stock.quant"]
                .with_context(inventory_mode=True)
                .create(create_vals)
            )
            _logger.debug("Creating quant %s with new inventory quantity", quant.id)
        quant._apply_inventory()

    def _edi_wms_lot_names(self):
        """Return the names the lot reported by the WMS can have.

        The first one is the name of the lot created when it does not exist.
        Modules reporting a lot in other keys of the content extend it.
        """
        self.ensure_one()
        lot_name = self.content.get("lot")
        return [lot_name] if lot_name else []

    def _edi_wms_prepare_lot_values(self, product, lot_name):
        """Return the values of the lot to create for the product."""
        return {"product_id": product.id, "name": lot_name}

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
                        "name": product.display_name,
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
            self.browse(error_ids).write({"error": reason})

    def _get_location(self, warehouse, stock_type):
        """Return the location of the stock type in the warehouse.

        A stock type of the warehouse without location raises an error.
        """
        return warehouse._get_location_by_stock_type(stock_type, required=True)
