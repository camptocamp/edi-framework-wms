# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _edi_wms_cancel_unconfirmed_context(self):
        # OVERRIDE: the WMS confirms a batch as a whole, and a delivery of the
        # batch with nothing confirmed will never ship. The context of
        # `_edi_wms_keep_batch_context()` keeps it in its batch, when the
        # project needs the batch to still show what was sent to the WMS.
        context = super()._edi_wms_cancel_unconfirmed_context()
        return {**context, **self._edi_wms_keep_batch_context()}

    def _edi_wms_detach_backorders_from_exported_batch(self):
        """Take the backorders out of the batch already exported to the WMS.

        A backorder follows the batch of its delivery, but an exported batch
        is never exported again: the backorder must go to the WMS on its own,
        or in a new batch. The lock of the sent records is bypassed.
        """
        to_detach = self.filtered(
            lambda backorder: backorder.batch_id.edi_exported_on
        ).with_context(edi_lock_output_bypass=True)
        to_detach.batch_id = False
        # The positions in the exported batch mean nothing out of it, and could
        # match the wrong line of the next confirmation.
        to_detach.move_ids.batch_position = False
        # The lock also checks the computed fields (e.g. the scheduled date).
        to_detach.env.flush_all()

    @api.model
    def _edi_wms_export_delivery_pickings(self, pickings, exchange_type, warehouse):
        # OVERRIDE: a delivery of a batch is exported with its batch, never
        # alone. The batch is exported when it is in progress, in the warehouse
        # of the backend, and not exported yet.
        batches = pickings.batch_id.filtered(
            lambda batch: (
                not batch.edi_exported_on
                and batch.state == "in_progress"
                and batch.picking_type_id.warehouse_id == warehouse
            )
        )
        if batches:
            _logger.info(
                "Exporting %d delivery batch pickings to WMS (type %s)",
                len(batches),
                exchange_type.code,
            )
            for batch in batches:
                batch._edi_wms_export(exchange_type)
        return super()._edi_wms_export_delivery_pickings(
            pickings.filtered(lambda pick: not pick.batch_id),
            exchange_type,
            warehouse,
        )
