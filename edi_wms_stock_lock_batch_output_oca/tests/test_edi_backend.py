# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from unittest import mock

from odoo.tests import tagged

from .common import EdiWmsStockLockBatchCommon

ALREADY_SENT = "This record was already exchanged between the WMS and the ERP"


@tagged("post_install", "-at_install")
class TestEdiBackend(EdiWmsStockLockBatchCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()
        cls.handler = cls.env[cls.sender_model.model]

    def _pending(self, record):
        """Return a new exchange of `record` ready to be sent."""
        exchange_record = record._edi_create_exchange_record(self.exchange_type)
        exchange_record._set_file_content("{}")
        exchange_record.edi_exchange_state = "output_pending"
        return exchange_record

    def _send_pending(self, exchange_record):
        """Send `exchange_record` with a handler that does nothing."""
        with mock.patch.object(type(self.handler), "send", return_value="ok"):
            return self.backend.exchange_send(exchange_record)

    def test_batch_locks_its_transfers(self):
        """A transfer sent with its batch is not sent again on its own."""
        exchange_record = self._pending(self.picking)
        batch = self._create_batch(self.picking)
        self._send_pending(self._pending(batch))
        self._send_pending(exchange_record)
        self.assertEqual(exchange_record.edi_exchange_state, "output_error_on_send")
        self.assertEqual(exchange_record.exchange_error, ALREADY_SENT)
