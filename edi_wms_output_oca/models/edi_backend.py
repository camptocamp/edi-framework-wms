# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class EdiBackend(models.Model):
    _inherit = "edi.backend"

    def _exchange_send(self, exchange_record):
        # OVERRIDE: refuse to send again a record already exported to the WMS.
        # Raised here, inside the send, the refusal is handled as any other
        # send error (error state, notification, retry).
        record = exchange_record.record.exists()
        if record and isinstance(record, self.pool["edi.wms.export.consumer.mixin"]):
            record._edi_wms_check_export_once(exchange_record)
        return super()._exchange_send(exchange_record)
