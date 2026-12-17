Expiry dates in the receptions reported by a WMS, on top of
`edi_wms_stock_reception_oca` and `product_expiry`.

- A reception can report an `expiry_date`: it is set on the lot of the move
  line, and names the lot when the message has no `lot`.
- A receipt with an expired lot is validated without asking to confirm it: the
  goods are already booked at the WMS.

Without this module, the `expiry_date` of a message is ignored.
