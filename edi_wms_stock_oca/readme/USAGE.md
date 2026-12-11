- Open an operation type (*Inventory > Configuration > Operation Types*) of
  type *Receipt* or *Delivery*, and set its *WMS Export Exchange Type*: the
  output exchange type used to export its transfers and batches. An
  operation type without it is not exported.
- Select transfers or batches and run the action *Export to WMS* to export
  them by hand: each record is exported with the exchange type of its
  operation type.
- Once the exchange type is sent (and flagged *Lock record on send*), the
  key fields of the exported records are locked. Users of the group *Bypass
  EDI output lock* can still change them.
