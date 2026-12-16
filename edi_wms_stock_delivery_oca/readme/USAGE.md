- Set the *WMS Export Exchange Type* on the outgoing operation types of the
  warehouse (see `edi_wms_stock_output_oca`). The cron *EDI WMS: export
  delivery pickings* exports the ready deliveries of the warehouse of the exchange
  type's backend. A delivery that is not fully available when its picking
  policy asks for it, or that belongs to a batch not in progress, is not
  exported.
- A WMS integration applies a confirmation with the helpers of
  `stock.picking` and `stock.picking.batch`:
  `_edi_wms_select_move_to_confirm()`, `_edi_wms_set_confirmed_tracking_ref()`,
  `_edi_wms_set_confirmed_carrier_name()` (to override),
  `_edi_wms_cancel_unconfirmed()`,
  `_edi_wms_detach_backorders_from_exported_batch()` and
  `_edi_wms_validate_delivery()`.
