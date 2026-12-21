# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging

from odoo import api, models
from odoo.osv import expression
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

    def _edi_wms_cancel_unconfirmed_context(self):
        """Return the context to cancel the deliveries with nothing confirmed.

        Empty by default: a module extends it to change how the cancellation
        affects the records the deliveries belong to.
        """
        return {}

    def _edi_wms_cancel_unconfirmed(self):
        """Cancel the deliveries with nothing confirmed by the WMS.

        The WMS confirms the deliveries it was sent: one with nothing
        confirmed will never ship. The context of
        `_edi_wms_cancel_unconfirmed_context()` is applied. The lock of the
        sent records is bypassed.
        """
        pickings = self.with_context(
            edi_lock_output_bypass=True, **self._edi_wms_cancel_unconfirmed_context()
        )
        pickings.action_cancel()
        # The lock also checks the computed fields (e.g. the scheduled date).
        pickings.env.flush_all()

    @api.model
    def _edi_wms_delivery_search_domain(self, warehouse, picking_types):
        """Domain selecting outgoing pickings eligible for WMS export."""
        return expression.AND(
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
        # - Selects all the deliveries eligible for export (assigned, not
        #   exported yet)
        # - Sends them one by one: a record the export refuses is logged by
        #   the exchange, and tried again in the next run
        wh = exchange_type.backend_id.warehouse_id
        domain = self._edi_wms_delivery_search_domain(wh, picking_types)
        pickings_to_export = self.search(domain)
        if not pickings_to_export:
            _logger.info("No new delivery pickings to export to WMS on WH %s", wh.name)
            return
        self._edi_wms_export_delivery_pickings(pickings_to_export, exchange_type, wh)

    @api.model
    def _edi_wms_export_delivery_pickings(self, pickings, exchange_type, warehouse):
        """Export the deliveries found by the cron, one exchange per delivery.

        This is the hook to extend to export other records together with the
        deliveries, or instead of some of them.

        :param pickings: the deliveries eligible for export
        :param exchange_type: the exchange type to export them with
        :param warehouse: the warehouse of the backend of the exchange type
        """
        if not pickings:
            return
        _logger.info(
            "Exporting %d delivery pickings to WMS (type %s)",
            len(pickings),
            exchange_type.code,
        )
        for picking in pickings:
            picking._edi_wms_export(exchange_type)
