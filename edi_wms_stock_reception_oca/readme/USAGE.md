- Set the *WMS Export Exchange Type* on the incoming operation types of the
  warehouse (see `edi_wms_stock_output_oca`). The cron *EDI WMS: export
  reception pickings* exports the due receipts of the warehouse of the exchange
  type's backend. Set *Send once* on the exchange type to never export a
  receipt twice (see `edi_send_once_oca`).
- The `reception` and `cancelation` lines of the *Stock Move Content* (see
  `edi_wms_stock_movement_oca`) use these keys:
  - `reference`: the name of the receipt, `position`: the position of the move,
    `product`: the internal reference of the product, `quantity`, `stock_type`
    (a stock type of the warehouse, `free` when empty);
  - `lot`: for the tracked products (`expiry_date` with `edi_wms_stock_reception_expiry_oca`);
  - `purchase_order_number`: optional, to find the move when the reference
    does not match. Override `_get_content_purchase_order_number()` when a
    WMS sends a placeholder for a missing number.
