- Set the *WMS Export Exchange Type* on the incoming operation types of the
  warehouse (see `edi_wms_stock_output_oca`). The cron *EDI WMS: export
  reception pickings* exports the due receipts of the warehouse of the exchange
  type's backend.
- A WMS integration creates one *Stock Move Content* per reported line
  (menu *EDI > Stock Move Content*), with a JSON `content` using these keys:
  - `movement_type`: `reception`, `cancelation`, `correction` or `internal`;
  - `reference`: the name of the receipt or of its batch (`reception`,
    `cancelation`), `position`: the position of the move (or the batch
    position), `product`: the internal reference of the product,
    `quantity`, `stock_type` (a stock type of the warehouse, `free` when
    empty) and, for an `internal` movement, `old_stock_type`;
  - `lot`, `expiry_date`: for the tracked products;
  - `purchase_order_number`: optional, to find the move when the reference
    does not match. Override `_get_content_purchase_order_number()` when a
    WMS sends a placeholder for a missing number.
- The cron *EDI WMS: process stock movements* processes the contents not yet
  processed. A content with an error can be sent back to the queue with the
  *EDI Reset to Process* button.
