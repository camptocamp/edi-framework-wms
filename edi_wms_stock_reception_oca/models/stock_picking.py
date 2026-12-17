# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging

from odoo import api, models
from odoo.fields import Domain

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    @api.model
    def _purchase_split_date_assign_domain(self, key, tz):
        # OVERRIDE: a receipt sent to the WMS never gets another line, the WMS
        # would not know about it.
        domain = super()._purchase_split_date_assign_domain(key, tz)
        return Domain(domain) & Domain("wms_exported", "=", False)

    @api.model
    def _edi_wms_reception_search_domain(self, warehouse, picking_types):
        """Domain selecting incoming pickings eligible for WMS export.

        A receipt is due on its Deadline, the day the goods arrive at the
        warehouse, or on its Scheduled Date when it has no Deadline (e.g. a
        customer return). A receipt due on an earlier day that was not
        exported yet is still exported.
        """
        __, today_end = self._edi_wms_get_today_start_end(warehouse)
        return Domain.AND(
            [
                [("picking_type_id", "in", picking_types.ids)],
                Domain("date_deadline", "<", today_end)
                | (
                    Domain("date_deadline", "=", False)
                    & Domain("scheduled_date", "<", today_end)
                ),
                self._edi_wms_common_search_domain(warehouse),
            ]
        )

    @api.model
    def _edi_wms_cron_reception_export(self):
        """Export the due receptions to the WMS, per exchange type.

        The receptions are those of the incoming operation types that have a
        WMS exchange type, in the warehouse of its backend.
        """
        picking_types = self.env["stock.picking.type"]._edi_wms_export_types("incoming")
        if not picking_types:
            _logger.warning(
                "No incoming operation type set up for WMS export, "
                "skipping WMS reception export"
            )
            return
        for exchange_type, types in picking_types.grouped(
            "edi_wms_exchange_type_id"
        ).items():
            self._edi_wms_reception_export(exchange_type, types)

    @api.model
    def _edi_wms_reception_export(self, exchange_type, picking_types):
        """Export the due receptions of `picking_types` with `exchange_type`."""
        # - Selects the pickings due today or earlier, and not wms_exported
        # - If picking is part of a batch > send the batch and flag batch +
        #   batch's pickings as wms_exported
        # - If picking not part of a batch > send + flag as wms_exported
        # - A picking or batch the export refuses is logged, and tried again
        #   in the next run
        wh = exchange_type.backend_id.warehouse_id
        domain = self._edi_wms_reception_search_domain(wh, picking_types)
        pickings_to_export = self.search(domain)
        if not pickings_to_export:
            _logger.info("No new reception pickings to export to WMS on WH %s", wh.name)
            return
        # A batch is due as soon as one of its pickings is. The pickings of a
        # sent batch are flagged as sent, so they are never selected again.
        batch_pickings = pickings_to_export.batch_id
        if batch_pickings:
            _logger.info(
                "Exporting %d reception batch pickings to WMS (type %s)",
                len(batch_pickings),
                exchange_type.code,
            )
            for batch in batch_pickings:
                self._edi_wms_export_one(batch, exchange_type)
        _logger.info(
            "Exporting %d reception pickings to WMS (type %s)",
            len(pickings_to_export),
            exchange_type.code,
        )
        for picking in pickings_to_export.filtered(lambda pick: not pick.batch_id):
            self._edi_wms_export_one(picking, exchange_type)
