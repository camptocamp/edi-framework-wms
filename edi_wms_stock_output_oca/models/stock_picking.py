# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# @author Iván Todorovich <ivan.todorovich@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging
from datetime import datetime, time, timedelta

import pytz

from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    _name = "stock.picking"
    # The consumer mixin is repeated after the export mixin, which inherits it,
    # to keep it after that one in the bases when another module added it to
    # the model before this one is loaded, e.g. when this module is loaded
    # after the others because a new dependency of it is being installed.
    _inherit = [
        "stock.picking",
        "edi.wms.export.consumer.mixin",
        "edi.exchange.consumer.mixin",
    ]

    @api.model
    def _edi_wms_warehouse_tz(self, warehouse):
        """Return the time zone of the warehouse, UTC if its partner has none.

        Override it to set the default of a project.
        """
        return pytz.timezone(warehouse.partner_id.tz or "UTC")

    def _edi_wms_get_today_start_end(self, warehouse):
        """Return the warehouse's local today as naive UTC bounds.

        The start is included and the end excluded: it is the next local
        midnight, so the day also has the right length on DST changes.

        The WMS flows work by warehouse day: the export crons of the receipts
        and deliveries use these bounds to select the transfers due today or
        before, and the dates of the transfers are stored as naive UTC.
        """
        wh_tz = self._edi_wms_warehouse_tz(warehouse)
        today = datetime.now(wh_tz).date()

        def local_midnight_utc(day):
            local_midnight = wh_tz.localize(datetime.combine(day, time.min))
            return local_midnight.astimezone(pytz.UTC).replace(tzinfo=None)

        today_start = local_midnight_utc(today)
        today_end = local_midnight_utc(today + timedelta(days=1))
        return today_start, today_end

    @api.model
    def _edi_wms_export_one(self, record, exchange_type):
        """Export ``record``, a record exported to a WMS (e.g. a picking).

        One the export refuses (e.g. a line without position) is logged and
        left for the next run, without stopping the export of the others.
        """
        try:
            with self.env.cr.savepoint():
                record._edi_wms_export(exchange_type)
        except UserError as error:
            _logger.error("%s not exported to WMS: %s", record.display_name, error)

    def _line_renumber_needed(self):
        self.ensure_one()
        return super()._line_renumber_needed() and not self.edi_exported_on

    def _edi_wms_pre_export_hook(self):
        if any(pick.state not in ("waiting", "confirmed", "assigned") for pick in self):
            raise UserError(
                self.env._("Only waiting and ready pickings can be exported to WMS")
            )
        if any(pick.edi_exported_on for pick in self):
            raise UserError(self.env._("Cannot export already exported picking"))
        if not all(move.position for move in self.move_ids):
            raise UserError(self.env._("Cannot export picking with missing positions"))
        return super()._edi_wms_pre_export_hook()
