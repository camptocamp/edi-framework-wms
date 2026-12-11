# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tools import mute_logger

from .common import ProductExportTestCommon


class TestProductPackaging(ProductExportTestCommon):
    """Tests for EDI WMS packaging booleans, constraints and triggers."""

    def _create_packaging(self, **kwargs):
        """Create a ready packaging of the test product, with the given values."""
        vals = {
            "product_id": self.product.id,
            "uom_id": self.env.ref("uom.product_uom_dozen").id,
            "packaging_length": 500.0,
            "width": 300.0,
            "height": 200.0,
            "weight": 25.0,
        }
        vals.update(kwargs)
        return self.env["product.packaging"].create(vals)

    # --- wms_ready_sync ---

    def test_ready_sync_when_all_fields_filled(self):
        """wms_ready_sync is True when all required fields are set."""
        packaging = self._create_packaging()
        self.assertTrue(packaging.wms_ready_sync)

    def test_not_ready_sync_when_weight_missing(self):
        """wms_ready_sync is False when weight is zero."""
        packaging = self._create_packaging(weight=0)
        self.assertFalse(packaging.wms_ready_sync)

    def test_not_ready_sync_when_dimension_missing(self):
        """wms_ready_sync is False when a dimension is missing."""
        packaging = self._create_packaging(packaging_length=0)
        self.assertFalse(packaging.wms_ready_sync)

    def test_unece_packaging_level_is_set_independently_of_uom(self):
        """unece_packaging_level is a plain field, not derived from the UoM."""
        packaging = self._create_packaging(unece_packaging_level=2)
        self.assertEqual(packaging.unece_packaging_level, 2)
        other_uom = self.env.ref("uom.product_uom_cm")
        packaging.write({"uom_id": other_uom.id})
        self.assertEqual(packaging.unece_packaging_level, 2)

    def test_not_ready_sync_when_unece_code_missing(self):
        """wms_ready_sync is False when the UoM has no UNECE code linked."""
        uom_without_code = self.env["uom.uom"].create(
            {
                "name": "Test UoM without code",
                "relative_factor": 1,
                "relative_uom_id": self.env.ref("uom.product_uom_unit").id,
            }
        )
        self.assertFalse(uom_without_code.unece_code)
        packaging = self._create_packaging(uom_id=uom_without_code.id)
        self.assertFalse(packaging.wms_ready_sync)

    def test_ready_sync_recomputes_on_write(self):
        """wms_ready_sync updates when fields change."""
        packaging = self._create_packaging(height=0)
        self.assertFalse(packaging.wms_ready_sync)
        packaging.with_context(skip_edi_wms_product=True).write({"height": 100.0})
        self.assertTrue(packaging.wms_ready_sync)

    # --- wms_exported constraints ---

    def test_exported_packaging_allows_dimension_weight_update(self):
        """Dimension and weight fields can be updated on synced packagings."""
        packaging = self._create_packaging()
        packaging.write({"wms_exported": True})
        # These should NOT raise
        packaging.write({"weight": 50.0})
        self.assertEqual(packaging.weight, 50.0)
        packaging.write({"packaging_length": 999.0})
        self.assertEqual(packaging.packaging_length, 999.0)
        packaging.write({"width": 111.0, "height": 222.0})
        self.assertEqual(packaging.width, 111.0)

    def test_exported_packaging_blocks_uom_change(self):
        """Changing uom_id on a synced packaging raises UserError."""
        packaging = self._create_packaging()
        packaging.write({"wms_exported": True})
        other_uom = self.env.ref("uom.product_uom_cm")
        with self.assertRaisesRegex(UserError, r"Cannot change uom_id on packaging"):
            packaging.write({"uom_id": other_uom.id})

    def test_exported_packaging_blocks_product_change(self):
        """Changing product_id on a synced packaging raises UserError."""
        packaging = self._create_packaging()
        packaging.write({"wms_exported": True})
        with self.assertRaisesRegex(
            UserError, r"Cannot change product_id on packaging"
        ):
            packaging.write({"product_id": self.product.id})

    def test_exported_packaging_dimension_changes_not_sent(self):
        """Dimension changes on synced packaging do not trigger WMS export."""
        self.product.edi_payload_set_output({"name": "Test"})
        packaging = self._create_packaging()
        packaging.write({"wms_exported": True})
        with patch(
            "odoo.addons.edi_wms_product_oca.models.product_product."
            "ProductProduct._edi_wms_product_trigger"
        ) as mock:
            packaging.write({"weight": 99.0})
            mock.assert_not_called()

    def test_admin_can_uncheck_exported_to_reexport(self):
        """Admin unchecking wms_exported unlocks the packaging for re-export."""
        self.product.edi_payload_set_output({"name": "Test"})
        packaging = self._create_packaging()
        packaging.write({"wms_exported": True})
        self.assertTrue(packaging.wms_exported)
        # Admin unchecks synced
        packaging.write({"wms_exported": False})
        self.assertFalse(packaging.wms_exported)
        # Now uom_id can be changed again
        other_uom = self.env.ref("uom.product_uom_cm")
        packaging.write({"uom_id": other_uom.id})
        self.assertEqual(packaging.uom_id, other_uom)

    def test_unsynced_packaging_can_be_modified(self):
        """An unsynced packaging can be freely modified."""
        packaging = self._create_packaging()
        packaging.write({"weight": 50.0})
        self.assertEqual(packaging.weight, 50.0)

    @mute_logger("odoo.models.unlink")
    def test_unsynced_packaging_can_be_deleted(self):
        """An unsynced packaging can be deleted."""
        packaging = self._create_packaging()
        packaging.unlink()
        self.assertFalse(packaging.exists())

    # --- Trigger product export ---

    def test_create_packaging_triggers_product_export(self):
        """Creating a ready packaging triggers a product export job."""
        # First, ensure the product has been exported at least once
        self.product.edi_payload_set_output({"name": "Test"})
        exchange_type = self.exchange_type
        with patch(
            "odoo.addons.edi_wms_product_oca.models.product_product."
            "ProductProduct._edi_wms_product_trigger"
        ) as mock:
            self._create_packaging()
            mock.assert_called_once_with(exchange_type)

    def test_create_packaging_no_trigger_when_not_ready(self):
        """Creating a non-ready packaging does not trigger export."""
        self.product.edi_payload_set_output({"name": "Test"})
        with patch(
            "odoo.addons.edi_wms_product_oca.models.product_product."
            "ProductProduct._edi_wms_product_trigger"
        ) as mock:
            self._create_packaging(weight=0)
            mock.assert_not_called()

    def test_create_packaging_no_trigger_when_product_not_exported(self):
        """Creating a ready packaging does not trigger if product has no payload yet."""
        self.assertFalse(self.product.edi_payload_get_output())
        with patch(
            "odoo.addons.edi_wms_product_oca.models.product_product."
            "ProductProduct._edi_wms_product_trigger"
        ) as mock:
            self._create_packaging()
            mock.assert_not_called()

    def test_update_packaging_triggers_export_when_becomes_ready(self):
        """Updating a packaging to become ready triggers product export."""
        self.product.edi_payload_set_output({"name": "Test"})
        packaging = self._create_packaging(weight=0)
        exchange_type = self.exchange_type
        with patch(
            "odoo.addons.edi_wms_product_oca.models.product_product."
            "ProductProduct._edi_wms_product_trigger"
        ) as mock:
            packaging.write({"weight": 25.0})
            mock.assert_called_once_with(exchange_type)

    def test_exported_packaging_does_not_trigger_export(self):
        """A synced packaging does not trigger export (it's already done)."""
        self.product.edi_payload_set_output({"name": "Test"})
        packaging = self._create_packaging()
        packaging.write({"wms_exported": True})
        with patch(
            "odoo.addons.edi_wms_product_oca.models.product_product."
            "ProductProduct._edi_wms_product_trigger"
        ) as mock:
            # Trying to write should raise, but even if context bypasses,
            # the trigger should not fire for synced packagings
            packaging.with_context(skip_edi_wms_product=True).write({"weight": 50.0})
            mock.assert_not_called()
