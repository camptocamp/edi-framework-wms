# Copyright 2026 Camptocamp SA
# @author Akim Juillerat <akim.juillerat@camptocamp.com>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from unittest import mock

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestEdiWmsHandler(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.generate = cls.env["edi.wms.handler.generate"]
        cls.send = cls.env["edi.wms.handler.send"]
        cls.uom_kg = cls.env.ref("uom.product_uom_kgm")

    def _exchange_record(self, record):
        exchange_record = mock.Mock()
        exchange_record.record.exists.return_value = record
        return exchange_record

    def test_map_uom_returns_uppercased_unece_code(self):
        """The UoM is sent as its upper case UNECE code."""
        self.uom_kg.write({"unece_code": "kgm"})
        self.assertEqual(self.generate._map_uom(self.uom_kg), "KGM")

    def test_map_uom_raises_when_no_unece_code(self):
        """A UoM without UNECE code cannot be sent."""
        self.uom_kg.write({"unece_code": False})
        with self.assertRaisesRegex(
            UserError, "No unece code found for this Unit of Measure"
        ):
            self.generate._map_uom(self.uom_kg)

    def test_send_refuses_exported_record(self):
        """A record already exported is not sent again."""
        record = mock.Mock(wms_exported=True)
        with self.assertRaisesRegex(UserError, "This record was already exported"):
            self.send._raise_error_if_already_sent(self._exchange_record(record))

    def test_send_accepts_record_not_exported(self):
        """A record not exported yet can be sent."""
        record = mock.Mock(wms_exported=False)
        self.send._raise_error_if_already_sent(self._exchange_record(record))

    def test_set_record_exported(self):
        """Sending flags the record as exported."""
        record = mock.Mock(wms_exported=False)
        self.send.set_record_exported(self._exchange_record(record))
        self.assertTrue(record.wms_exported)

    def test_api_key_group(self):
        """The WMS API key group is shipped with code `wms`."""
        group = self.env.ref("edi_wms_oca.api_key_group_wms")
        self.assertEqual(group.code, "wms")
