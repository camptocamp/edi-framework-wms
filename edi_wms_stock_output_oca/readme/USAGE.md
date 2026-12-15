- Open an operation type (*Inventory > Configuration > Operation Types*) of
  type *Receipt* or *Delivery*, and set its *WMS Export Exchange Type*: the
  output exchange type used to export its transfers. An operation type
  without it is not exported.
- Select transfers and run the action *EDI Export to WMS* to export them by
  hand: each transfer is exported with the exchange type of its operation
  type.
- Open the output exchange type (*EDI > Configuration > Exchange Types*) of a
  WMS backend: tick *Send only once* if the WMS must receive a transfer only
  once (see `edi_send_once_oca`).
