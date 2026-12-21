# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import fields, models
from odoo.exceptions import UserError


class StockPickingBatch(models.Model):
    _name = "stock.picking.batch"
    # The consumer mixin is repeated after the export mixin, which inherits it,
    # to keep it after that one in the bases when another module added it to
    # the model before this one is loaded, e.g. when this module is loaded
    # after the others because a new dependency of it is being installed.
    _inherit = [
        "stock.picking.batch",
        "edi.wms.export.consumer.mixin",
        "edi.exchange.consumer.mixin",
    ]

    wms_exported_picking_ids = fields.One2many(
        "stock.picking",
        "wms_batch_id",
        string="Done transfers",
        check_company=True,
    )

    def _line_renumber_needed(self):
        self.ensure_one()
        return super()._line_renumber_needed() and not self.edi_exported_on

    def _edi_wms_pre_export_hook(self):
        if any(batch.state != "in_progress" for batch in self):
            raise UserError(
                self.env._("Only in progress batch pickings can be exported to WMS")
            )
        if any(batch.edi_exported_on for batch in self):
            raise UserError(self.env._("Cannot export already exported batch picking"))
        if not all(move.batch_position for move in self.move_ids):
            raise UserError(
                self.env._("Cannot export batch picking with missing positions")
            )
        return super()._edi_wms_pre_export_hook()

    def write(self, values):
        res = super().write(values)
        if exported_on := values.get("edi_exported_on"):
            for batch in self:
                batch.picking_ids.write(
                    {"edi_exported_on": exported_on, "wms_batch_id": batch.id}
                )
        return res
