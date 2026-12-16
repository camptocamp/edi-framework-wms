# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from unittest.mock import patch

from psycopg2.errors import SerializationFailure

from odoo.exceptions import UserError

from .common import CONTENT_LOGGER, StockReceptionTestCommon


class TestInventoryCorrection(StockReceptionTestCommon):
    def test_change_existing_quantity(self):
        """A correction changes the quantity of the existing quant."""
        self.assertEqual(self.product.qty_available, 0)
        self._update_quantity(self.product, 10)
        self.assertEqual(self.product.qty_available, 10)
        correction_json = {
            "movement_type": "correction",
            "product": self.product.default_code,
            "quantity": -5,
            "stock_type": "free",
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(self.product.qty_available, 5)

    def test_create_missing_quantity(self):
        """A correction creates the quant that does not exist."""
        self.assertEqual(self.product.qty_available, 0)
        correction_json = {
            "movement_type": "correction",
            "product": self.product.default_code,
            "quantity": 5,
            "stock_type": "free",
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(self.product.qty_available, 5)

    def test_remove_existing_quantity(self):
        """A correction with a negative quantity removes stock from the quant."""
        self.assertEqual(self.product.qty_available, 0)
        self._update_quantity(self.product, 10)
        self.assertEqual(self.product.qty_available, 10)
        correction_json = {
            "movement_type": "correction",
            "product": self.product.default_code,
            "quantity": -10,
            "stock_type": "free",
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(self.product.qty_available, 0)

    def test_create_missing_quantity_quarantine(self):
        """A correction in quarantine stock creates the quant in that location."""
        correction_json = {
            "movement_type": "correction",
            "product": self.product.default_code,
            "quantity": 5,
            "stock_type": "quarantine",
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("location_id.usage", "=", "internal"),
            ]
        )
        self.assertEqual(quant.location_id, self.warehouse.wh_quarantine_stock_loc_id)
        self.assertEqual(quant.quantity, 5)

    def test_quarantine_without_quarantine_location(self):
        """The quarantine location of a warehouse without one is refused."""
        self.warehouse.wh_quarantine_stock_loc_id = False
        with self.assertRaisesRegex(UserError, "No Quarantine Location is set"):
            self.env["edi.wms.stock.move.content"]._get_location(
                self.warehouse, "quarantine"
            )

    def _correction_json(self, stock_type="free"):
        """Return the content of a correction of the product in the stock type."""
        return {
            "movement_type": "correction",
            "product": self.product.default_code,
            "quantity": 5,
            "stock_type": stock_type,
        }

    def test_quarantine_correction_without_quarantine_location(self):
        """A failing correction does not block the other ones.

        Scenario:
            1. Remove the Quarantine Location of the warehouse.
            2. Receive a correction in quarantine stock, and another one in free
               stock, in the same run.
        Expected:
            - The free stock correction is applied.
            - The lock stock correction is processed with an error.
        """
        self.warehouse.wh_quarantine_stock_loc_id = False
        quarantine_record, free_record = self._process_incoming_messages(
            [self._correction_json("quarantine"), self._correction_json("free")]
        )

        error = (
            f"Could not process the correction of product {self.product.default_code}"
            ": No Quarantine Location is set on warehouse "
            f"{self.warehouse.display_name}"
        )
        with self.assertLogs(CONTENT_LOGGER, level="WARNING") as logs:
            self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertEqual([log.getMessage() for log in logs.records], [error])
        self.assertEqual(self.product.qty_available, 5)
        self.assertFalse(free_record.error)
        self.assertTrue(quarantine_record.process_date)
        self.assertEqual(quarantine_record.error, error)

    def test_reset_failed_correction(self):
        """A failed correction is applied once reset to process.

        Scenario:
            1. Remove the Quarantine Location of the warehouse.
            2. Receive a correction in quarantine stock: it fails.
            3. Set the Quarantine Location back, and reset the correction.
        Expected:
            - The correction is applied on the next run, without error.
        """
        quarantine_location = self.warehouse.wh_quarantine_stock_loc_id
        self.warehouse.wh_quarantine_stock_loc_id = False
        record = self._process_incoming_messages([self._correction_json("quarantine")])
        with self.assertLogs(CONTENT_LOGGER, level="WARNING") as logs:
            self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        error = (
            f"Could not process the correction of product {self.product.default_code}"
            ": No Quarantine Location is set on warehouse "
            f"{self.warehouse.display_name}"
        )
        self.assertEqual([log.getMessage() for log in logs.records], [error])
        self.assertEqual(record.error, error)

        self.warehouse.wh_quarantine_stock_loc_id = quarantine_location
        record.action_reset_to_process()
        self.assertFalse(record.process_date)
        self.assertFalse(record.error)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()

        self.assertTrue(record.process_date)
        self.assertFalse(record.error)
        self.assertEqual(
            self.product.with_context(location=quarantine_location.id).qty_available, 5
        )

    def test_reset_processed_correction(self):
        """A correction that was applied is not reset, as it would apply twice."""
        record = self._process_incoming_messages([self._correction_json()])
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        record.action_reset_to_process()
        self.assertTrue(record.process_date)

    def test_cron_progress(self):
        """The cron reports the messages it processed and those left.

        Scenario:
            1. Receive two corrections.
            2. Process the messages one at a time.
        Expected:
            - The first run reports one message processed, and one left.
            - The second run reports one message processed, and none left.
        """
        self._process_incoming_messages(
            [self._correction_json(), self._correction_json()]
        )
        content_model = self.env["edi.wms.stock.move.content"]
        content_model._edi_wms_cron_process_incoming_move(limit=1)
        self.commit_progress.assert_called_once_with(1, remaining=1)
        self.commit_progress.reset_mock()
        content_model._edi_wms_cron_process_incoming_move(limit=1)
        self.commit_progress.assert_called_once_with(1, remaining=0)
        self.assertEqual(self.product.qty_available, 10)

    def test_correction_concurrency_error(self):
        """A concurrency error stops the run, so that it is retried later.

        Scenario:
            1. Receive a correction, whose processing hits a concurrency error.
        Expected:
            - The error is raised.
            - The correction is not flagged with an error.
        """
        record = self._process_incoming_messages([self._correction_json()])
        with (
            patch.object(
                type(self.env["edi.wms.stock.move.content"]),
                "_process_correction",
                side_effect=SerializationFailure(),
            ),
            self.assertRaises(SerializationFailure),
        ):
            self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertFalse(record.error)

    def test_change_existing_quantity_lot(self):
        """A correction changes the quantity of the quant of a lot."""
        lot_name = "TEST-LOT"
        lot = self.env["stock.lot"].create(
            {"name": lot_name, "product_id": self.product_lot.id}
        )
        self.assertEqual(self.product_lot.qty_available, 0)
        self._update_quantity(self.product_lot, 10, lot=lot)
        self.assertEqual(self.product_lot.qty_available, 10)
        correction_json = {
            "movement_type": "correction",
            "product": self.product_lot.default_code,
            "quantity": -5,
            "stock_type": "free",
            "lot": lot_name,
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(self.product_lot.qty_available, 5)

    def test_create_missing_quantity_lot(self):
        """A correction creates the quant of a lot."""
        lot_name = "TEST-LOT"
        self.assertEqual(self.product_lot.qty_available, 0)
        correction_json = {
            "movement_type": "correction",
            "product": self.product_lot.default_code,
            "quantity": 5,
            "stock_type": "free",
            "lot": lot_name,
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(self.product_lot.qty_available, 5)

    def test_change_existing_quantity_expiry_date(self):
        """A correction identifies the lot by its expiry date when it has no name."""
        expiry_date = "2026-07-01"
        lot = self.env["stock.lot"].create(
            {"name": expiry_date, "product_id": self.product_expiry.id}
        )
        self.assertEqual(self.product_expiry.qty_available, 0)
        self._update_quantity(self.product_expiry, 10, lot=lot)
        self.assertEqual(self.product_expiry.qty_available, 10)
        correction_json = {
            "movement_type": "correction",
            "product": self.product_expiry.default_code,
            "quantity": -5,
            "stock_type": "free",
            "expiry_date": expiry_date,
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(self.product_expiry.qty_available, 5)

    def test_create_missing_quantity_expiry_datet(self):
        """A correction creates the lot named by the expiry date when it has no name."""
        expiry_date = "2026-07-01"
        self.assertEqual(self.product_expiry.qty_available, 0)
        correction_json = {
            "movement_type": "correction",
            "product": self.product_expiry.default_code,
            "quantity": 5,
            "stock_type": "free",
            "expiry_date": expiry_date,
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        self.assertEqual(self.product_expiry.qty_available, 5)

    def _get_lot_quants(self, product):
        """Return the quants of the product in the stock location, lot included."""
        quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", product.id),
                ("location_id", "=", self.stock_location.id),
            ]
        )
        return quants.filtered("lot_id"), quants.filtered(lambda q: not q.lot_id)

    def test_change_existing_quantity_lot_with_untracked_quant(self):
        """A correction of a lot ignores the quant of the product without lot."""
        lot_name = "TEST-LOT"
        lot = self.env["stock.lot"].create(
            {"name": lot_name, "product_id": self.product_lot.id}
        )
        # Stock without lot, e.g. imported before lots were tracked
        self._update_quantity(self.product_lot, 10)
        self._update_quantity(self.product_lot, 10, lot=lot)
        correction_json = {
            "movement_type": "correction",
            "product": self.product_lot.default_code,
            "quantity": -5,
            "stock_type": "free",
            "lot": lot_name,
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        lot_quant, no_lot_quant = self._get_lot_quants(self.product_lot)
        self.assertEqual(lot_quant.lot_id, lot)
        self.assertEqual(lot_quant.quantity, 5)
        self.assertEqual(no_lot_quant.quantity, 10)

    def test_create_missing_quantity_lot_with_untracked_quant(self):
        """A correction creates the quant of a lot next to the one without lot."""
        lot_name = "TEST-LOT"
        self._update_quantity(self.product_lot, 10)
        correction_json = {
            "movement_type": "correction",
            "product": self.product_lot.default_code,
            "quantity": 5,
            "stock_type": "free",
            "lot": lot_name,
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        lot_quant, no_lot_quant = self._get_lot_quants(self.product_lot)
        self.assertEqual(lot_quant.lot_id.name, lot_name)
        self.assertEqual(lot_quant.quantity, 5)
        self.assertEqual(no_lot_quant.quantity, 10)

    def test_correction_ignores_package_and_owner_quants(self):
        """A correction never adjusts stock in a package or with an owner.

        Scenario:
            1. Put 10 units of a product in a package, and 10 more owned by a
               partner, in the free stock area.
            2. Receive a WMS correction adding 5 units of that product.
        Expected:
            - The stock in the package and the owned stock keep 10 units each.
            - The 5 units are booked on new stock without package nor owner.
        """
        package = self.env["stock.package"].create({"name": "TEST-PACKAGE"})
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.stock_location, 10, package_id=package
        )
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.stock_location, 10, owner_id=self.partner
        )
        correction_json = {
            "movement_type": "correction",
            "product": self.product.default_code,
            "quantity": 5,
            "stock_type": "free",
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("location_id", "=", self.stock_location.id),
            ]
        )
        package_quant = quants.filtered(lambda q: q.package_id == package)
        owner_quant = quants.filtered(lambda q: q.owner_id == self.partner)
        plain_quant = quants.filtered(lambda q: not q.package_id and not q.owner_id)
        self.assertEqual(package_quant.quantity, 10)
        self.assertEqual(owner_quant.quantity, 10)
        self.assertEqual(plain_quant.quantity, 5)

    def test_change_existing_quantity_duplicated_quants(self):
        """A correction merges duplicated stock of the same product.

        Scenario:
            1. Have 10 units of a product split in two separate stock records
               of 5 units in the free stock area, as left by concurrent stock
               operations.
            2. Receive a WMS correction removing 3 units of that product.
        Expected:
            - The stock is merged into a single record of 7 units.
        """
        self.env["stock.quant"].create(
            [
                {
                    "product_id": self.product.id,
                    "location_id": self.stock_location.id,
                    "quantity": 5,
                }
            ]
            * 2
        )
        correction_json = {
            "movement_type": "correction",
            "product": self.product.default_code,
            "quantity": -3,
            "stock_type": "free",
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("location_id", "=", self.stock_location.id),
            ]
        )
        self.assertEqual(quant.quantity, 7)

    def test_change_existing_quantity_duplicated_quants_not_merged(self):
        """A correction still applies when duplicated stock can't be merged.

        Scenario:
            1. Have 10 units of a product split in two separate stock records
               of 5 units in the free stock area.
            2. Merging them fails, e.g. because of a concurrent transaction.
            3. Receive a WMS correction removing 7 units of that product.
        Expected:
            - The correction is applied on one of the records only.
            - The product ends up with 3 units in total.
        """
        self.env["stock.quant"].create(
            [
                {
                    "product_id": self.product.id,
                    "location_id": self.stock_location.id,
                    "quantity": 5,
                }
            ]
            * 2
        )
        correction_json = {
            "movement_type": "correction",
            "product": self.product.default_code,
            "quantity": -7,
            "stock_type": "free",
        }
        exchange_record = self._create_incoming_message([correction_json])
        self._split_incoming_message(exchange_record)
        with patch.object(
            self.registry["stock.quant"], "_merge_quants"
        ) as mocked_merge:
            self.env["edi.wms.stock.move.content"]._edi_wms_cron_process_incoming_move()
        mocked_merge.assert_called_once()
        quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("location_id", "=", self.stock_location.id),
            ]
        )
        self.assertEqual(sorted(quants.mapped("quantity")), [-2, 5])
