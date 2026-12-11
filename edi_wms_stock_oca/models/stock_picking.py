# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# @author Iván Todorovich <ivan.todorovich@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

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
        "edi.lock.output.consumer.mixin",
    ]

    wms_batch_id = fields.Many2one(
        "stock.picking.batch",
        string="Transfer Exported in Batch",
        check_company=True,
        help="Batch associated to this transfer",
        index=True,
        copy=False,
    )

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
        """Export ``record``, a picking or a batch.

        One the export refuses (e.g. a line without position) is logged and
        left for the next run, without stopping the export of the others.
        """
        try:
            with self.env.cr.savepoint():
                record._edi_wms_export(exchange_type)
        except UserError as error:
            _logger.error("%s not exported to WMS: %s", record.display_name, error)

    def _edi_lock_output_is_locked(self):
        return super()._edi_lock_output_is_locked() | self.filtered("wms_exported")

    def _edi_lock_output_message(self):
        return self.env._(
            "This record is locked because it has already been exported to WMS."
        )

    def _edi_wms_keep_batch_context(self):
        """Return the context keeping cancelled transfers in their batch.

        Used when the WMS cancels transfers of an exported batch, which keeps
        showing what was sent. Empty by default: override it when a module
        detaches cancelled transfers from their batch.
        """
        return {}

    def _line_renumber_needed(self):
        self.ensure_one()
        return super()._line_renumber_needed() and not self.wms_exported

    def _edi_lock_output_fields(self):
        res = super()._edi_lock_output_fields()
        return list(
            set(
                res
                + [
                    "company_id",
                    "name",
                    "partner_id",
                    "picking_type_id",
                    "scheduled_date",
                    "batch_id",
                ]
            )
        )

    def _edi_wms_pre_export_hook(self):
        if any(pick.state not in ("waiting", "confirmed", "assigned") for pick in self):
            raise UserError(
                self.env._("Only waiting and ready pickings can be exported to WMS")
            )
        if any(pick.wms_exported for pick in self):
            raise UserError(self.env._("Cannot export already exported picking"))
        if any(pick.batch_id for pick in self):
            raise UserError(self.env._("Cannot export single picking part of a batch"))
        if not all(move.position for move in self.move_ids):
            raise UserError(self.env._("Cannot export picking with missing positions"))
        return super()._edi_wms_pre_export_hook()

    def _get_possible_batches_domain(self):
        # An exported batch is never exported again: a transfer added to it
        # would never reach the WMS.
        domain = super()._get_possible_batches_domain()
        return Domain(domain) & Domain("wms_exported", "=", False)

    def _get_possible_pickings_domain(self):
        # A transfer already exported must not join a new batch: the batch
        # would send it to the WMS a second time.
        domain = super()._get_possible_pickings_domain()
        return Domain(domain) & Domain("wms_exported", "=", False)
