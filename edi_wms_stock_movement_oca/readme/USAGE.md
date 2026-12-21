- A WMS integration creates one *Stock Move Content* per reported line
  (menu *EDI > Stock Move Content*), with a JSON `content` using these keys:
  - `movement_type`: `correction` or `internal` (`reception` and
    `cancelation` with `edi_wms_stock_reception_oca`);
  - `reference`: the reference of the line;
  - `product`: the internal reference of the product, `quantity`,
    `stock_type` (a stock type of the warehouse, `free` when empty) and, for
    an `internal` movement, `old_stock_type`;
  - `lot`: for the tracked products (`expiry_date` with `edi_wms_stock_movement_expiry_oca`).
- The cron *EDI WMS: process stock movements* processes the contents not yet
  processed. A content with an error can be sent back to the queue with the
  *EDI Reset to Process* button.
- To add a type of movement, extend `_edi_wms_movement_operations()`,
  `_edi_wms_sort_movement()` and `_edi_wms_process_operation()` of the
  content model.
