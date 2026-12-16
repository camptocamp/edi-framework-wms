# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.exceptions import UserError


class EdiWmsExportConsumerMixin(models.AbstractModel):
    """Features shared by the records exported to a WMS."""

    _name = "edi.wms.export.consumer.mixin"
    _inherit = "edi.exchange.consumer.mixin"
    _description = "Common features for the records exported to a WMS"

    wms_exported = fields.Boolean(
        string="Exported to WMS", readonly=True, copy=False, tracking=True
    )

    def _edi_wms_exchange_sent(self, exchange_record):
        """Flag the record as exported when its exchange was sent.

        Only for the exchange types exporting a record once.
        """
        self.ensure_one()
        if exchange_record.type_id.wms_export_once:
            self.wms_exported = True

    def _edi_wms_check_export_once(self, exchange_record):
        """Refuse to send an exchange of a record already exported.

        Only for the exchange types exporting a record once.
        """
        self.ensure_one()
        if exchange_record.type_id.wms_export_once and self.wms_exported:
            raise UserError(self.env._("This record was already exported"))
