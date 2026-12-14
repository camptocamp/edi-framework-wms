# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from unittest import mock

from odoo.tests import tagged

from .common import EdiWmsStockLockCommon

ALREADY_SENT = "This record was already exchanged between the WMS and the ERP"


@tagged("post_install", "-at_install")
class TestEdiBackend(EdiWmsStockLockCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()
        cls.handler = cls.env[cls.sender_model.model]

    def _pending(self, record=None, exchange_type=None):
        """Return a new exchange of `record` ready to be sent."""
        exchange_type = exchange_type or self.exchange_type
        exchange_record = (record or self.picking)._edi_create_exchange_record(
            exchange_type
        )
        exchange_record._set_file_content("{}")
        exchange_record.edi_exchange_state = "output_pending"
        return exchange_record

    def _send(self, exchange_record):
        """Send `exchange_record` with a handler that does nothing."""
        with mock.patch.object(type(self.handler), "send", return_value="ok"):
            return self.backend.exchange_send(exchange_record)

    def test_first_send(self):
        """The first exchange of a locking type is sent, and locks the record."""
        exchange_record = self._pending()
        self._send(exchange_record)
        self.assertEqual(exchange_record.edi_exchange_state, "output_sent")
        self.assertIn(self.picking, self.picking._edi_lock_output_is_locked())

    def test_second_send_refused(self):
        """Of two pending exchanges of a record, only the first one is sent."""
        first, second = self._pending(), self._pending()
        self._send(first)
        self._send(second)
        self.assertEqual(second.edi_exchange_state, "output_error_on_send")
        self.assertEqual(second.exchange_error, ALREADY_SENT)

    def test_retry_after_error(self):
        """An exchange in error on a record not locked yet is sent again."""
        exchange_record = self._pending()
        exchange_record.edi_exchange_state = "output_error_on_send"
        self._send(exchange_record)
        self.assertEqual(exchange_record.edi_exchange_state, "output_sent")

    def test_type_not_locking_is_not_refused(self):
        """An exchange of a type that does not lock the records is sent."""
        other_type = self.exchange_type.copy(
            {"code": "test_wms_other_type", "lock_record_on_send": False}
        )
        self._send(self._pending())
        exchange_record = self._pending(exchange_type=other_type)
        self._send(exchange_record)
        self.assertEqual(exchange_record.edi_exchange_state, "output_sent")
