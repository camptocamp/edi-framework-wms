# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class EdiExchangeRecord(models.Model):
    _inherit = "edi.exchange.record"

    # States of an output exchange meaning that the record reached the WMS.
    # Override to add or remove states.
    _edi_wms_sent_states = (
        "output_sent",
        "output_sent_and_processed",
        "output_sent_and_error",
    )

    def write(self, vals):
        # OVERRIDE: tell the records exported to a WMS that their exchange was
        # sent, in the same transaction as the state.
        res = super().write(vals)
        if vals.get("edi_exchange_state") in self._edi_wms_sent_states:
            self._edi_wms_notify_sent()
        return res

    def _edi_wms_notify_sent(self):
        """Delegate to the related records exported to a WMS."""
        consumer_model = self.pool["edi.wms.export.consumer.mixin"]
        for exchange_record in self.filtered(lambda rec: rec.direction == "output"):
            record = exchange_record.record.exists()
            if record and isinstance(record, consumer_model):
                record._edi_wms_exchange_sent(exchange_record)
