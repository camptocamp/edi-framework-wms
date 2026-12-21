# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

# Code of the EDI configuration trigger selecting the product export types
EXPORT_TRIGGER = "edi_wms_product_export"


class ProductProduct(models.Model):
    _name = "product.product"
    _inherit = ["edi.send.once.consumer.mixin", "product.product"]

    # `edi_exported_on` (of the mixin) tells the products sent to the WMS: the
    # export trigger tells a first export from an update, and the only-once
    # fields are frozen, from it. An administrator clears it to unlock the
    # product and export it again.

    @api.model
    def _edi_wms_product_exchange_types(self):
        """Return the exchange types the products are exported to the WMS with.

        They are the exchange types of the active global EDI configurations
        of the products with the *WMS product export* trigger: the WMS
        integration modules ship one for their exchange type, and the users
        can change it per backend.
        """
        confs = self.env["edi.configuration"].search(
            [
                ("is_global", "=", True),
                ("trigger_id.code", "=", EXPORT_TRIGGER),
                ("model_name", "=", self._name),
                ("type_id", "!=", False),
            ]
        )
        # Archived exchange types are not used: archiving one stops its export
        return confs.type_id.filtered("active")

    def _edi_wms_product_export_required_fields(self):
        """Fields required for the first export, tracked at every change."""
        return {
            "name",
            "default_code",
            "uom_id",
        }

    def _edi_wms_product_export_only_once_fields(self):
        """Fields required for the first export, locked once the product is exported."""
        return {
            "is_storable",
            "tracking",
        }

    def _edi_wms_product_export_untracked_required_fields(self):
        """Fields required for the first export, but never tracked nor locked."""
        return {
            "weight",
        }

    def _edi_wms_product_export_anytime_fields(self):
        """Fields tracked at every change, before and after the first export."""
        return {
            "active",
            "barcode",
        }

    def _edi_wms_product_export_optional_fields(self):
        """Fields tracked at every change, but not required for the first export.

        They are among the anytime fields: the product is ready without them,
        or their requirement depends on the product
        (see ``_edi_wms_product_tracking_fields_ok``).
        """
        return set()

    def _edi_wms_product_tracking_fields_ok(self):
        """Tell if the product is complete as far as its stock tracking goes.

        Extend it if the WMS needs more for some products (e.g. the expiration
        dates of the products tracked by lot).
        """
        self.ensure_one()
        return bool(self.is_storable)

    def _edi_wms_product_tracked_fields(self):
        """Fields whose change could trigger a WMS product update EDI record."""
        return (
            self._edi_wms_product_export_required_fields()
            | self._edi_wms_product_export_only_once_fields()
            | self._edi_wms_product_export_anytime_fields()
        )

    def _edi_wms_product_export_trigger_fields(self):
        """Fields whose change could trigger a WMS export, the first one included.

        Untracked required fields never trigger an update, but they can still
        complete a product for its first export.
        """
        return (
            self._edi_wms_product_tracked_fields()
            | self._edi_wms_product_export_untracked_required_fields()
        )

    def _edi_wms_ready_for_first_export(self):
        """Tell if the product has everything the WMS needs for its first export."""
        self.ensure_one()
        required_fields_ok = all(
            self[fname] for fname in self._edi_wms_product_export_required_fields()
        )
        only_once_fields_ok = all(
            self[fname]
            for fname in self._edi_wms_product_export_only_once_fields()
            if self._fields[fname].type != "boolean"
        )
        untracked_required_fields_ok = all(
            self[fname]
            for fname in self._edi_wms_product_export_untracked_required_fields()
        )

        tracking_fields_ok = self._edi_wms_product_tracking_fields_ok()
        optional_fields = self._edi_wms_product_export_optional_fields()
        other_fields_ok = all(
            self[fname]
            for fname in self._edi_wms_product_export_anytime_fields()
            if self._fields[fname].type != "boolean" and fname not in optional_fields
        )
        return (
            required_fields_ok
            and only_once_fields_ok
            and untracked_required_fields_ok
            and tracking_fields_ok
            and other_fields_ok
        )

    @api.model_create_multi
    def create(self, vals_list):
        # OVERRIDE: export the new products that are ready.
        res = super().create(vals_list)
        for rec, vals in zip(res, vals_list, strict=False):
            rec._edi_wms_export_if_needed(vals)
        return res

    def write(self, vals):
        # OVERRIDE: export the products whose tracked fields changed.
        res = super().write(vals)
        self._edi_wms_export_if_needed(vals)
        return res

    def _edi_wms_export_if_needed(self, vals):
        """Create the export records for the products changed by ``vals``.

        Nothing is exported when the context key ``skip_edi_wms_product`` is
        set (it lets data fixes and imports change the products without
        telling the WMS), or when no exchange type is set up (see
        ``_edi_wms_product_exchange_types``).
        """
        if self.env.context.get("skip_edi_wms_product"):
            return
        tracked = self._edi_wms_product_export_trigger_fields() & set(vals)
        if not tracked:
            return
        exchange_types = self._edi_wms_product_exchange_types()
        if not exchange_types:
            return
        for record in self:
            if (
                not record.edi_exported_on and record._edi_wms_ready_for_first_export()
            ) or (
                # Already exported once: only a change of the required or
                # anytime fields exports it again
                record.edi_exported_on
                and (
                    self._edi_wms_product_export_required_fields()
                    | self._edi_wms_product_export_anytime_fields()
                )
                & set(vals)
            ):
                for exchange_type in exchange_types:
                    record._edi_wms_product_trigger(exchange_type)

    def action_edi_wms_send(self):
        """Export the ready products now, without waiting for the ETA.

        Create the EDI records of the products eligible for a manual export,
        and have their jobs run immediately: the context key ``edi_job__eta`` of
        ``edi_queue_oca`` skips the ETA of the exchange type (ignored when that
        module is not installed).

        If any products are not eligible for export, return a warning
        notification listing them.

        :raise UserError: when no exchange type is set up
        """
        exchange_types = self._edi_wms_product_exchange_types()
        if not exchange_types:
            raise UserError(
                self.env._("No exchange type is set up to send products to the WMS.")
            )
        exchange_records_created = self.env["edi.exchange.record"]
        not_ready = self.env["product.product"]
        for product in self:
            if product._edi_wms_ready_for_first_export():
                for exchange_type in exchange_types:
                    exchange_records_created |= product._edi_create_exchange_record(
                        exchange_type.with_context(edi_job__eta=None)
                    )
            else:
                not_ready |= product

        if not_ready:
            product_lines = "\n".join(
                f"{p.display_name} (ID: {p.id})" for p in not_ready
            )
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": self.env._("Some products were not sent to WMS"),
                    "message": self.env._(
                        "The following products are not ready for export:\n%s",
                        product_lines,
                    ),
                    "type": "warning",
                    "sticky": True,
                },
            }
        return True

    def _edi_wms_product_trigger(self, exchange_type):
        """Create the export record of the product, unless the export is disabled.

        The export is disabled by ``edi_disable_auto`` on the product or on its
        template, or by an archived exchange type.
        """
        self.ensure_one()
        if (
            self.edi_disable_auto
            or self.product_tmpl_id.edi_disable_auto
            or not exchange_type.sudo().active
        ):
            return
        return self._edi_create_exchange_record(exchange_type)

    @api.constrains(lambda self: list(self._edi_wms_product_export_only_once_fields()))
    def _edi_wms_check_exported_only_once_fields(self):
        """Refuse to change the only-once fields of a product already exported."""
        for product in self:
            if product.edi_exported_on:
                raise ValidationError(
                    self.env._("WMS exported fields are not allowed to be modified.")
                )

    def _edi_send_once_exchange_sent(self, exchange_record):
        # OVERRIDE: the product export types are not sent only once (the
        # products are sent again when they change), but the date of the
        # export is what tells the first export from an update. The ready
        # packagings are exported with the product: same date.
        if exchange_record.type_id not in self._edi_wms_product_exchange_types():
            return super()._edi_send_once_exchange_sent(exchange_record)
        self.ensure_one()
        now = fields.Datetime.now()
        self.edi_exported_on = now
        self.packaging_ids.filtered(
            lambda pack: pack.wms_ready_sync and not pack.edi_exported_on
        ).edi_exported_on = now

    def action_edi_send_once_reset(self):
        # OVERRIDE: the packagings are exported with the product: they are
        # reset with it, and unlocked.
        res = super().action_edi_send_once_reset()
        self.sudo().packaging_ids.write({"edi_exported_on": False})
        return res
