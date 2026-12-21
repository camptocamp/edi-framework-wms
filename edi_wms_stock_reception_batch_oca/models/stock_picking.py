# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    @api.model
    def _edi_wms_export_reception_pickings(self, pickings, exchange_type):
        # OVERRIDE: a batch is due as soon as one of its receipts is, and it
        # is exported instead of its receipts. The receipts of a sent batch
        # are flagged as sent, so they are never selected again.
        batches = pickings.batch_id
        if batches:
            _logger.info(
                "Exporting %d reception batch pickings to WMS (type %s)",
                len(batches),
                exchange_type.code,
            )
            for batch in batches:
                self._edi_wms_export_one(batch, exchange_type)
        return super()._edi_wms_export_reception_pickings(
            pickings.filtered(lambda pick: not pick.batch_id), exchange_type
        )
