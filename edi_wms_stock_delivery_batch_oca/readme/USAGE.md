- Group the deliveries in a batch and set it in progress. The cron *EDI WMS:
  export delivery pickings* exports the batch with the exchange type of the
  operation type of its deliveries, once (see `edi_send_once_oca`).
- A WMS integration applies the confirmation of a batch with the helpers:
  `stock.picking._edi_wms_cancel_unconfirmed()` (the deliveries of the batch with
  nothing confirmed stay in it when `_edi_wms_keep_batch_context()` says so),
  `stock.picking._edi_wms_detach_backorders_from_exported_batch()` and
  `stock.picking.batch._edi_wms_validate_delivery()`.
