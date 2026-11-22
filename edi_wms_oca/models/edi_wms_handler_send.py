# Copyright 2026 Camptocamp SA
# @author Akim Juillerat <akim.juillerat@camptocamp.com>
# @author Ricardo Almeida Soares <ricardo.almeidasoares@camptocamp.com>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models
from odoo.exceptions import UserError


class EdiWmsHandlerSend(models.AbstractModel):
    _name = "edi.wms.handler.send"
    _inherit = "edi.oca.component.handler"
    _description = "Base handler to send WMS payloads"

    def _raise_error_if_already_sent(self, exchange_record):
        """Refuse to send a record already exported to the WMS."""
        record = exchange_record.record.exists()
        if record.wms_exported:
            raise UserError(self.env._("This record was already exported"))

    def set_record_exported(self, exchange_record):
        """Flag the record of `exchange_record` as exported to the WMS."""
        record = exchange_record.record.exists()
        record.wms_exported = True
