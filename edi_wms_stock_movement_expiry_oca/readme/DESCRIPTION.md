Expiry dates in the corrections reported by a WMS, on top of
`edi_wms_stock_movement_oca` and `product_expiry`.

- A correction can report an `expiry_date`: the lot it applies to is the one
  named by the `lot` or by the expiry date.
- The lot a correction creates gets the expiry date.

Without this module, the `expiry_date` of a message is ignored.
