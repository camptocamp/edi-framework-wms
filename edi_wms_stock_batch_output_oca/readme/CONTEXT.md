A batch sent to a WMS stands for all its transfers: they must not be sent
again alone, nor must new transfers join the batch once the WMS works on it.
Keeping this apart from `edi_wms_stock_output_oca` lets the WMS flows that
only export transfers work without the batches.
