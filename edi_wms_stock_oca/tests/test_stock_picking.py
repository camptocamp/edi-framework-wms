# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import datetime as real_datetime
from datetime import timedelta
from unittest import mock

import pytz

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import EdiWmsStockCommon


@tagged("post_install", "-at_install")
class TestStockPicking(EdiWmsStockCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking = cls._create_picking()
        cls.picking.action_confirm()

    def test_pre_export_hook_ok(self):
        """A confirmed transfer with positions can be exported."""
        self.assertTrue(self.picking.move_ids.position)
        self.picking._edi_wms_pre_export_hook()

    def test_pre_export_hook_state(self):
        """A draft transfer cannot be exported."""
        draft = self._create_picking()
        with self.assertRaisesRegex(
            UserError, "^Only waiting and ready pickings can be exported to WMS$"
        ):
            draft._edi_wms_pre_export_hook()

    def test_pre_export_hook_already_exported(self):
        """A transfer already exported cannot be exported again."""
        self.picking.wms_exported = True
        with self.assertRaisesRegex(
            UserError, "^Cannot export already exported picking$"
        ):
            self.picking._edi_wms_pre_export_hook()

    def test_pre_export_hook_in_batch(self):
        """A transfer part of a batch is exported with its batch only."""
        self.picking.batch_id = self.env["stock.picking.batch"].create(
            {"picking_type_id": self.picking.picking_type_id.id}
        )
        with self.assertRaisesRegex(
            UserError, "^Cannot export single picking part of a batch$"
        ):
            self.picking._edi_wms_pre_export_hook()

    def test_pre_export_hook_missing_position(self):
        """A transfer with a line without position cannot be exported."""
        self.picking.move_ids.position = False
        with self.assertRaisesRegex(
            UserError, "^Cannot export picking with missing positions$"
        ):
            self.picking._edi_wms_pre_export_hook()

    def test_export_creates_exchange_record(self):
        """Exporting creates the exchange record of the exchange type."""
        self.picking.picking_type_id.edi_wms_exchange_type_id = self.exchange_type
        self.picking.action_edi_wms_export()
        record = self.picking.exchange_record_ids
        self.assertEqual(record.type_id, self.exchange_type)

    def test_export_disabled_auto(self):
        """A transfer with the automatic EDI disabled is not exported."""
        self.picking.edi_disable_auto = True
        self.assertFalse(self.picking._edi_wms_export(self.exchange_type))
        self.assertFalse(self.picking.exchange_record_ids)

    def test_export_refused_pre_export_check(self):
        """The pre export checks refuse the export on a WMS backend."""
        self.picking.wms_exported = True
        with self.assertRaisesRegex(
            UserError, "^Cannot export already exported picking$"
        ):
            self.picking._edi_wms_export(self.exchange_type)

    def test_export_one_logs_refused(self):
        """A record the export refuses is logged, without stopping the others."""
        self.picking.wms_exported = True
        with self.assertLogs(
            "odoo.addons.edi_wms_stock_oca.models.stock_picking", level="ERROR"
        ) as logs:
            self.env["stock.picking"]._edi_wms_export_one(
                self.picking, self.exchange_type
            )
        self.assertEqual(
            logs.output,
            [
                "ERROR:odoo.addons.edi_wms_stock_oca.models.stock_picking:"
                f"{self.picking.display_name} not exported to WMS: "
                "Cannot export already exported picking"
            ],
        )
        self.assertFalse(self.picking.exchange_record_ids)

    def test_search_domain(self):
        """The eligible transfers are the ready ones of the warehouse not exported."""
        domain = self.env["stock.picking"]._edi_wms_common_search_domain(self.warehouse)
        self.picking.move_ids.quantity = 10
        self.picking.action_assign()
        self.assertIn(self.picking, self.env["stock.picking"].search(domain))
        self.picking.wms_exported = True
        self.assertNotIn(self.picking, self.env["stock.picking"].search(domain))

    def test_keep_batch_context_empty(self):
        """No context is added to keep cancelled transfers in their batch."""
        self.assertEqual(self.picking._edi_wms_keep_batch_context(), {})

    def test_possible_batches_exclude_exported(self):
        """Exported batches and transfers are not offered to the auto batch."""
        batch = self._create_batch(self.picking)
        other = self._create_picking()
        other.action_confirm()
        self.assertIn(
            batch,
            self.env["stock.picking.batch"].search(
                other._get_possible_batches_domain()
            ),
        )
        batch.wms_exported = True
        self.assertNotIn(
            batch,
            self.env["stock.picking.batch"].search(
                other._get_possible_batches_domain()
            ),
        )
        other.wms_exported = True
        self.assertFalse(
            self.env["stock.picking"]
            .search(other._get_possible_pickings_domain())
            .filtered(lambda pick: pick == other)
        )

    def test_warehouse_tz_default(self):
        """The time zone of the warehouse is UTC when its partner has none."""
        self.warehouse.partner_id.tz = False
        self.assertEqual(
            self.env["stock.picking"]._edi_wms_warehouse_tz(self.warehouse),
            pytz.UTC,
        )

    def test_today_start_end(self):
        """Today is the local day of the warehouse, as UTC bounds."""
        self.warehouse.partner_id.tz = "Pacific/Auckland"
        now = fields.Datetime.now()
        start, end = self.picking._edi_wms_get_today_start_end(self.warehouse)
        self.assertEqual(end - start, timedelta(hours=24))
        tz = pytz.timezone("Pacific/Auckland")
        local_start = pytz.UTC.localize(start).astimezone(tz)
        self.assertEqual((local_start.hour, local_start.minute), (0, 0))
        self.assertLessEqual(start, now)
        self.assertGreater(end, now)

    def test_today_start_end_dst(self):
        """The day keeps its right length on a change of time."""
        self.warehouse.partner_id.tz = "Europe/Zurich"
        zone = pytz.timezone("Europe/Zurich")
        with mock.patch(
            "odoo.addons.edi_wms_stock_oca.models.stock_picking.datetime"
        ) as dt:
            dt.now.return_value = zone.localize(real_datetime(2026, 3, 29, 12, 0))
            dt.combine = real_datetime.combine
            start, end = self.picking._edi_wms_get_today_start_end(self.warehouse)
        self.assertEqual(end - start, timedelta(hours=23))
