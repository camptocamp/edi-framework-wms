# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.exceptions import UserError


class EdiBackend(models.Model):
    _inherit = "edi.backend"

    def _exchange_send(self, exchange_record):
        # OVERRIDE: refuse to send again a record locked by a sent exchange.
        # Raised here, inside the send, the refusal is handled as any other
        # send error (error state, notification, retry).
        if exchange_record.type_id.lock_record_on_send:
            record = exchange_record.record.exists()
            if (
                record
                and isinstance(record, self.pool["edi.lock.output.consumer.mixin"])
                and record in record._edi_lock_output_is_locked()
            ):
                raise UserError(
                    self.env._(
                        "This record was already exchanged between the WMS and the ERP"
                    )
                )
        return super()._exchange_send(exchange_record)
