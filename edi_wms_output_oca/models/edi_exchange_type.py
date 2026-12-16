# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class EdiExchangeType(models.Model):
    _inherit = "edi.exchange.type"

    wms_export_once = fields.Boolean(
        string="Export to WMS only once",
        default=True,
        help="Flag the records as exported to the WMS once an exchange of this "
        "type is sent, and refuse to send another one for them. Untick it for a "
        "WMS accepting the same record more than once.",
    )
