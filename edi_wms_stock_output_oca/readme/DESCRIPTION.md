Export the transfers to a warehouse management system (WMS) through the EDI
framework.

It provides what the WMS flows of the stock records share:

- the *Exported on* date of transfers (`edi_send_once_oca`), and the rules that
  go with it: an exported transfer has its positions not renumbered anymore;
- the checks run before a transfer is exported to a WMS backend (state,
  positions...), which do not apply to the other exchanges of the same
  transfers, e.g. a despatch advice;
- the *WMS Export Exchange Type* of the operation types: each operation type
  tells which exchange type exports its transfers;
- to export a transfer to a WMS only once, tick *Send only once* on the output
  exchange type (`edi_send_once_oca`): the transfer gets its *Exported on* date
  when an exchange of the type is sent, and a second exchange is refused;
- the warehouse day: `_edi_wms_get_today_start_end` returns the bounds, as
  naive UTC datetimes, of the current day in the time zone of the warehouse.
  The export crons of the receipts and deliveries select the transfers due
  today or before with it, so the day starts at the local midnight of the
  warehouse whatever the time zone of the server and the changes of time;
- the base handler `edi.wms.handler.generate` (units of measure sent as
  UNECE codes).

The batches of transfers are handled by `edi_wms_stock_batch_output_oca`. The
inbound, outbound and inventory flows built on it are in separate modules, as
is the optional lock of the exported records (`edi_wms_stock_lock_output_oca`).
