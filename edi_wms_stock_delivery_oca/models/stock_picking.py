# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging

from odoo import api, models
from odoo.fields import Domain
from odoo.tools import float_compare

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _edi_wms_set_confirmed_tracking_ref(self, tracking_ref):
        """Set the tracking reference confirmed by the WMS on the transfers."""
        self.carrier_tracking_ref = tracking_ref

    def _edi_wms_set_confirmed_carrier_name(self, shipping_method):
        """Record the carrier of the shipping method confirmed by the WMS.

        Does nothing by default: the integration of a WMS knows how its
        shipping methods map to the carriers.

        :param shipping_method: the shipping method of the confirmation
        """
        return

    def _edi_wms_validate_delivery(self):
        """Validate the delivery confirmed by the WMS.

        The validation changes the lines of a delivery already sent (it splits
        them to create the backorder), which the lock of the sent records
        would refuse. The pending computations are flushed with the bypass: the
        lock also checks the computed fields (e.g. the scheduled date).
        """
        pickings = self.with_context(edi_lock_output_bypass=True)
        pickings.button_validate()
        pickings.env.flush_all()

    @api.model
    def _edi_wms_select_move_to_confirm(self, moves):
        """Return the move on which the WMS confirmation applies.

        Several moves can share a product and a position: a move and its
        splits, as `stock_move_position` carries the position over to them.
        The WMS reports a picked quantity per position, so it is applied to
        the oldest move still missing quantity, and spills over to the next
        one once that move is complete.

        :param moves: the moves sharing the product and the position
        :return: the move to confirm, empty if `moves` is
        """
        moves = moves.sorted("id")
        incomplete_moves = moves.filtered(
            lambda move: float_compare(
                move.quantity,
                move.product_uom_qty,
                precision_rounding=move.product_uom.rounding,
            )
            < 0
        )
        return (incomplete_moves or moves)[:1]

    def _edi_wms_cancel_unconfirmed(self):
        """Cancel the deliveries of a batch with nothing confirmed.

        The WMS confirms a batch as a whole: a delivery of the batch with
        nothing confirmed will never ship. The context of
        `_edi_wms_keep_batch_context()` is applied, to keep it in its batch when
        the project needs the batch to still show what was sent to the WMS.
        The lock of the sent records is bypassed.
        """
        pickings = self.with_context(
            edi_lock_output_bypass=True, **self._edi_wms_keep_batch_context()
        )
        pickings.action_cancel()
        # The lock also checks the computed fields (e.g. the scheduled date).
        pickings.env.flush_all()

    def _edi_wms_detach_backorders_from_exported_batch(self):
        """Take the backorders out of the batch already exported to the WMS.

        A backorder follows the batch of its delivery, but an exported batch
        is never exported again: the backorder must go to the WMS on its own,
        or in a new batch. The lock of the sent records is bypassed.
        """
        to_detach = self.filtered(
            lambda backorder: backorder.batch_id.wms_exported
        ).with_context(edi_lock_output_bypass=True)
        to_detach.batch_id = False
        # The positions in the exported batch mean nothing out of it, and could
        # match the wrong line of the next confirmation.
        to_detach.move_ids.batch_position = False
        # The lock also checks the computed fields (e.g. the scheduled date).
        to_detach.env.flush_all()

    @api.model
    def _edi_wms_delivery_search_domain(self, warehouse, picking_types):
        """Domain selecting outgoing pickings eligible for WMS export."""
        return Domain.AND(
            [
                [("picking_type_id", "in", picking_types.ids)],
                self._edi_wms_common_search_domain(warehouse),
            ]
        )

    @api.model
    def _edi_wms_cron_delivery_export(self):
        """Export the ready deliveries to the WMS, per exchange type.

        The deliveries are those of the outgoing operation types that have a
        WMS exchange type, in the warehouse of its backend.
        """
        picking_types = self.env["stock.picking.type"]._edi_wms_export_types("outgoing")
        if not picking_types:
            _logger.warning(
                "No outgoing operation type set up for WMS export, "
                "skipping WMS delivery export"
            )
            return
        for exchange_type, types in picking_types.grouped(
            "edi_wms_exchange_type_id"
        ).items():
            self._edi_wms_delivery_export(exchange_type, types)

    @api.model
    def _edi_wms_delivery_export(self, exchange_type, picking_types):
        """Export the ready deliveries of `picking_types` with `exchange_type`."""
        # - Selects all pickings eligible for export (state=assigned,
        #   wms_exported=False)
        # - If picking is part of a batch avoid to send it outside batch (the
        #   batch will be sent instead)
        # - If picking not part of a batch > send + flag as wms_exported
        wh = exchange_type.backend_id.warehouse_id
        domain = self._edi_wms_delivery_search_domain(wh, picking_types)
        pickings_to_export = self.search(domain)
        if not pickings_to_export:
            _logger.info("No new delivery pickings to export to WMS on WH %s", wh.name)
            return
        batch_pickings = pickings_to_export.batch_id.filtered(
            lambda batch: (
                not batch.wms_exported
                and batch.state == "in_progress"
                and batch.picking_type_id.warehouse_id == wh
            )
        )
        if batch_pickings:
            _logger.info(
                "Exporting %d delivery batch pickings to WMS (type %s)",
                len(batch_pickings),
                exchange_type.code,
            )
            for batch in batch_pickings:
                batch._edi_wms_export(exchange_type)
        _logger.info(
            "Exporting %d delivery pickings to WMS (type %s)",
            len(pickings_to_export),
            exchange_type.code,
        )
        for picking in pickings_to_export.filtered(lambda pick: not pick.batch_id):
            picking._edi_wms_export(exchange_type)
