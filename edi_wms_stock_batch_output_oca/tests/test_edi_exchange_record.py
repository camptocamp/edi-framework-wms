# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import tagged

from .common import EdiWmsStockBatchCommon


@tagged("post_install", "-at_install")
class TestEdiExchangeRecord(EdiWmsStockBatchCommon):
    def test_batch_flags_its_transfers(self):
        """Sending the exchange of a batch flags the batch and its transfers."""
        picking = self._create_picking()
        picking.action_confirm()
        batch = self._create_batch(picking)
        record = batch._edi_create_exchange_record(self.exchange_type)
        record.edi_exchange_state = "output_sent"
        self.assertTrue(batch.edi_exported_on)
        self.assertTrue(picking.edi_exported_on)
