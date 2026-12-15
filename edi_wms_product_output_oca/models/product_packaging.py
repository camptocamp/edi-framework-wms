# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError


class ProductPackaging(models.Model):
    _inherit = "product.packaging"

    # Stored so that the packagings ready for the WMS can be searched and shown in
    # the list; the product export only reads it on the packagings it creates or
    # changes.
    wms_ready_sync = fields.Boolean(
        string="WMS Ready",
        compute="_compute_edi_wms_ready_sync",
        store=True,
        help="Checked automatically when all required fields for the WMS are filled.",
    )
    # Set together with the *Exported on* date of the product, when its export is
    # sent: the ready packagings are exported with the product.
    edi_exported_on = fields.Datetime(
        string="Exported on",
        readonly=True,
        copy=False,
        help="When this packaging was exported to the WMS: the date of the "
        "export of its product. After that, the packaging unit and quantity "
        "cannot be changed. Resetting the export of the product "
        "resets it.",
    )

    def _edi_wms_required_fields(self):
        """Fields that must be filled for the packaging to be WMS-ready."""
        return {
            "weight",
        }

    @api.depends(lambda self: list(self._edi_wms_required_fields()))
    def _compute_edi_wms_ready_sync(self):
        """Flag the packagings with all the fields the WMS requires."""
        required = self._edi_wms_required_fields()
        for packaging in self:
            packaging.wms_ready_sync = all(packaging[fname] for fname in required)

    def write(self, vals):
        # OVERRIDE: refuse to change an exported packaging, then re-export the product.
        self._edi_wms_check_exported(vals)
        res = super().write(vals)
        self._edi_wms_trigger_product_export()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        # OVERRIDE: re-export the product of the new packagings that are ready.
        res = super().create(vals_list)
        res._edi_wms_trigger_product_export()
        return res

    def _edi_wms_exported_locked_fields(self):
        """Fields that cannot be changed once a packaging has been synced to WMS.

        The WMS identifies a packaging by its product and its quantity: changing
        them afterwards would make it a different packaging for the WMS.
        """
        return {"product_id", "qty"}

    def _edi_wms_check_exported(self, vals):
        """Raise if trying to modify locked fields on a synced packaging.

        Dimension and weight fields can still be updated in the UI but those
        changes are not sent to WMS.  Only the packaging unit (see
        ``product_packaging_uom.py``), the quantity and the product link are
        locked.  ``edi_exported_on`` itself is always writable
        (the reset of the export of the product resets it).
        """
        if self.env.context.get("skip_edi_wms_product"):
            return
        locked = self._edi_wms_exported_locked_fields() & set(vals)
        if not locked:
            return
        synced = self.filtered("edi_exported_on")
        if synced:
            raise UserError(
                self.env._(
                    "Cannot change %(fields)s on packaging(s) already exported "
                    "to WMS: %(names)s",
                    fields=", ".join(sorted(locked)),
                    names=", ".join(synced.mapped("display_name")),
                )
            )

    def _edi_wms_trigger_product_export(self):
        """Trigger product export for packagings that are ready but not yet synced."""
        if self.env.context.get("skip_edi_wms_product"):
            return
        exchange_types = self.env["product.product"]._edi_wms_product_exchange_types()
        if not exchange_types:
            return
        for packaging in self:
            if packaging.wms_ready_sync and not packaging.edi_exported_on:
                product = packaging.product_id
                # Only trigger if the product itself has been exported at least once
                if product.edi_exported_on:
                    for exchange_type in exchange_types:
                        product._edi_wms_product_trigger(exchange_type)
