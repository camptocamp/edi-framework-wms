# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from unittest import mock

from requests import Response

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import EdiWmsStockCommon


@tagged("post_install", "-at_install")
class TestHandlerSend(EdiWmsStockCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.handler = cls.env["edi.wms.handler.send"]
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()
        cls.exchange_record = cls.picking._edi_create_exchange_record(cls.exchange_type)

    def test_already_exported(self):
        """A transfer already exported is not sent again."""
        self.picking.wms_exported = True
        with self.assertRaisesRegex(UserError, "^This record was already exported$"):
            self.handler._raise_error_if_already_sent(self.exchange_record)

    def test_not_exported(self):
        """A transfer not exported can be sent."""
        self.handler._raise_error_if_already_sent(self.exchange_record)

    def test_set_record_exported(self):
        """Sending flags the transfer as exported."""
        self.handler.set_record_exported(self.exchange_record)
        self.assertTrue(self.picking.wms_exported)

    def test_send_calls_endpoint(self):
        """The payload is sent through the webservice endpoint of the type."""
        endpoint = self.env["webservice.endpoint"].create(
            {
                "name": "Test WMS endpoint",
                "tech_name": "test_wms_stock_oca",
                "backend_id": self.env["webservice.backend"]
                .create(
                    {
                        "name": "Test WMS",
                        "tech_name": "test_wms_stock_oca",
                        "protocol": "http",
                        "url": "https://wms.example.com",
                        "auth_type": "none",
                        "content_type": "application/json",
                    }
                )
                .id,
                "description": "Test WMS endpoint",
                "http_method": "post",
                "path": "inbound",
            }
        )
        self.exchange_type.webservice_endpoint_id = endpoint
        self.exchange_record._set_file_content("{}")
        response = Response()
        response.status_code = 200
        response._content = b"ok"
        with mock.patch.object(
            type(endpoint), "call", autospec=True, return_value=response
        ) as call:
            result = self.handler.send(self.exchange_record)
        self.assertEqual(result, b"ok")
        self.assertEqual(call.call_args.args[0], endpoint)
        self.assertEqual(call.call_args.kwargs["data"], "{}")
