Batches of receipts with a warehouse management system (WMS), on top of
`edi_wms_stock_reception_oca` and `edi_wms_stock_batch_output_oca`.

- A batch with a receipt due on the day is exported to the WMS instead of its
  receipts, once.
- The WMS reports a movement on the name of the batch, with the position of
  the line in the batch (when the position of the line in the receipt is
  ambiguous in the batch): the move is found with it.
- A receipt left without any open move by a cancelation stays in its batch
  when the project needs it (see `_edi_wms_keep_batch_context()` of
  `edi_wms_stock_batch_output_oca`).
