# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import api, fields, models
from odoo.exceptions import UserError


class EdiWmsExportConsumerMixin(models.AbstractModel):
    """Features shared by the records exported to a WMS (transfers, batches)."""

    _name = "edi.wms.export.consumer.mixin"
    _inherit = "edi.exchange.consumer.mixin"
    _description = "Common features for the records exported to a WMS"

    wms_exported = fields.Boolean(
        string="Exported to WMS", readonly=True, copy=False, tracking=True
    )

    def _edi_create_exchange_record(self, exchange_type, backend=None, vals=None):
        """Run the pre export checks when the exchange is with a WMS.

        The checks only gate the backends flagged as WMS: other exchanges of
        the same records (e.g. a despatch advice of a done transfer) are not
        refused.
        """
        backend = exchange_type.backend_id or backend
        if backend.wms_enabled:
            self._edi_wms_pre_export_hook()
        return super()._edi_create_exchange_record(
            exchange_type, backend=backend, vals=vals
        )

    def _edi_wms_export(self, exchange_type):
        """Create the exchange record exporting the record to the WMS."""
        self.ensure_one()
        if self.edi_disable_auto:
            return
        return self._edi_create_exchange_record(exchange_type)

    def _edi_wms_pre_export_hook(self):
        """Check that the records can be exported, raise a `UserError` if not.

        Extend it, calling `super()`, to add checks.
        """
        return

    def action_edi_wms_export(self):
        """Export the records with the exchange type of their operation type."""
        for picking_type, records in self.grouped("picking_type_id").items():
            exchange_type = picking_type.edi_wms_exchange_type_id
            if not exchange_type:
                raise UserError(
                    self.env._(
                        "Operation type %(picking_type)s is not set up for WMS export.",
                        picking_type=picking_type.display_name or "-",
                    )
                )
            for record in records:
                record._edi_wms_export(exchange_type)

    @api.model
    def _edi_wms_common_search_domain(self, warehouse):
        """Return the domain of the records of `warehouse` eligible for export."""
        return [
            ("picking_type_id.warehouse_id", "=", warehouse.id),
            ("state", "=", "assigned"),
            ("wms_exported", "=", False),
        ]
