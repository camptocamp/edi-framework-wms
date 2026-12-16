# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from unittest import mock

from odoo.orm.model_classes import add_to_registry
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

ALREADY_EXPORTED = "This record was already exported"


@tagged("post_install", "-at_install")
class TestEdiWmsExportConsumer(TransactionCase):
    """The records exported to a WMS are flagged once sent, and sent only once."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        from .fake_models import EdiWmsExportConsumerTest

        add_to_registry(cls.registry, EdiWmsExportConsumerTest)
        cls.registry._setup_models__(cls.env.cr, ["edi.wms.export.consumer.test"])
        cls.registry.init_models(
            cls.env.cr,
            ["edi.wms.export.consumer.test"],
            {"models_to_check": True},
        )
        cls.addClassCleanup(cls.registry.__delitem__, "edi.wms.export.consumer.test")
        cls.sender_model = cls.env["ir.model"].search(
            [("is_edi_sender", "=", True)], limit=1
        )
        cls.backend_type = cls.env["edi.backend.type"].create(
            {"name": "Test WMS", "code": "test_edi_wms_output_oca", "wms": True}
        )
        cls.backend = cls.env["edi.backend"].create(
            {"name": "Test WMS", "backend_type_id": cls.backend_type.id}
        )
        cls.exchange_type = cls.env["edi.exchange.type"].create(
            {
                "name": "Test WMS export",
                "code": "test_edi_wms_output_oca_export",
                "backend_id": cls.backend.id,
                "backend_type_id": cls.backend_type.id,
                "direction": "output",
                "send_model_id": cls.sender_model.id,
            }
        )
        cls.handler = cls.env[cls.sender_model.model]
        cls.record = cls.env["edi.wms.export.consumer.test"].create({"name": "Test"})

    def _pending(self, exchange_type=None):
        """Return a new exchange of the record, ready to be sent."""
        exchange_record = self.record._edi_create_exchange_record(
            exchange_type or self.exchange_type
        )
        exchange_record._set_file_content("{}")
        exchange_record.edi_exchange_state = "output_pending"
        return exchange_record

    def _send(self, exchange_record):
        """Send `exchange_record` with a handler that does nothing."""
        with mock.patch.object(type(self.handler), "send", return_value="ok"):
            return self.backend.exchange_send(exchange_record)

    def _not_once_type(self):
        return self.exchange_type.copy(
            {"code": "test_edi_wms_output_oca_not_once", "wms_export_once": False}
        )

    def test_default_is_once(self):
        """Exporting only once is the default of an exchange type."""
        self.assertTrue(self.exchange_type.wms_export_once)

    def test_sent_flags_the_record(self):
        """The record is flagged as exported when its exchange is sent."""
        exchange_record = self.record._edi_create_exchange_record(self.exchange_type)
        for state in ("output_sent", "output_sent_and_processed"):
            self.record.wms_exported = False
            exchange_record.edi_exchange_state = state
            self.assertTrue(self.record.wms_exported, state)

    def test_not_sent_does_not_flag_the_record(self):
        """The record is not flagged while its exchange is not sent."""
        exchange_record = self.record._edi_create_exchange_record(self.exchange_type)
        exchange_record.edi_exchange_state = "output_error_on_send"
        self.assertFalse(self.record.wms_exported)

    def test_not_once_does_not_flag_the_record(self):
        """An exchange of a type accepting many exports does not flag the record."""
        exchange_record = self.record._edi_create_exchange_record(self._not_once_type())
        exchange_record.edi_exchange_state = "output_sent"
        self.assertFalse(self.record.wms_exported)

    def test_unrelated_record_is_ignored(self):
        """An exchange of a record that is not exported to a WMS is ignored."""
        partner = self.env["res.partner"].create({"name": "Test WMS partner"})
        exchange_record = self.env["edi.exchange.record"].create(
            {
                "type_id": self.exchange_type.id,
                "backend_id": self.backend.id,
                "model": partner._name,
                "res_id": partner.id,
            }
        )
        exchange_record.edi_exchange_state = "output_sent"
        self.assertEqual(exchange_record.edi_exchange_state, "output_sent")

    def test_send_flags_the_record(self):
        """Sending the exchange flags the record as exported."""
        exchange_record = self._pending()
        self._send(exchange_record)
        self.assertEqual(exchange_record.edi_exchange_state, "output_sent")
        self.assertTrue(self.record.wms_exported)

    def test_send_refused_when_already_exported(self):
        """An exchange of a record already exported is not sent."""
        exchange_record = self._pending()
        self.record.wms_exported = True
        self._send(exchange_record)
        self.assertEqual(exchange_record.edi_exchange_state, "output_error_on_send")
        self.assertEqual(exchange_record.exchange_error, ALREADY_EXPORTED)

    def test_second_exchange_refused_once_the_first_is_sent(self):
        """Of two pending exchanges of a record, only the first one is sent."""
        first, second = self._pending(), self._pending()
        self._send(first)
        self._send(second)
        self.assertEqual(second.edi_exchange_state, "output_error_on_send")
        self.assertEqual(second.exchange_error, ALREADY_EXPORTED)

    def test_retry_after_error_is_sent(self):
        """An exchange in error on a record not exported yet is sent again."""
        exchange_record = self._pending()
        exchange_record.edi_exchange_state = "output_error_on_send"
        self._send(exchange_record)
        self.assertEqual(exchange_record.edi_exchange_state, "output_sent")

    def test_not_once_is_not_refused(self):
        """A type accepting many exports is sent again, and does not flag."""
        exchange_record = self._pending(self._not_once_type())
        self.record.wms_exported = True
        self._send(exchange_record)
        self.assertEqual(exchange_record.edi_exchange_state, "output_sent")
