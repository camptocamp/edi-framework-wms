# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simone.orsi@camptocamp.com>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests.common import TransactionCase


class TestQueueJobChannel(TransactionCase):
    def test_channel(self):
        """The WMS channel is `root.edi_wms`."""
        channel = self.env.ref("edi_wms_queue_oca.queue_job_channel_edi_wms")
        self.assertEqual(channel.complete_name, "root.edi_wms")
