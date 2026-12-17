# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from unittest.mock import patch

from .common import StockDeliveryBatchTestCommon


class TestLockBypassContext(StockDeliveryBatchTestCommon):
    """The changes made by the confirmation of a batch bypass the lock.

    The lock of the sent records is provided by an optional module: here we
    only check that the context key it reads is set.
    """

    def test_validate_batch_context(self):
        """The validation of a batch bypasses the lock of the sent records."""
        batch = self._make_batch([[(self.product, 3)]])
        with patch.object(type(batch), "action_done", autospec=True) as done:
            batch._edi_wms_validate_delivery()
        done.assert_called_once()
        self.assertTrue(done.call_args.args[0].env.context["edi_lock_output_bypass"])

    def test_detach_backorders_context(self):
        """The backorders leave an exported batch with the lock bypassed."""
        batch = self._make_batch([[(self.product, 3)]])
        batch.edi_exported_on = "2026-01-01 10:00:00"
        picking = batch.picking_ids
        contexts = []
        picking_cls = type(picking)
        original_write = picking_cls.write

        def _write(records, vals):
            """Keep the context of the writes of the detachment."""
            contexts.append(records.env.context)
            return original_write(records, vals)

        with patch.object(picking_cls, "write", _write):
            picking._edi_wms_detach_backorders_from_exported_batch()
        self.assertTrue(contexts)
        self.assertTrue(all(ctx.get("edi_lock_output_bypass") for ctx in contexts))
        self.assertFalse(picking.batch_id)
