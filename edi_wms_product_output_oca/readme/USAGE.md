**Automatic export on save.** When a product is created or changed, the
module looks at the changed fields:

- the *first export* is created as soon as the product is ready: name,
  internal reference, unit of measure, weight, barcode and storable are set;
- once exported, a change of the name, the internal reference, the unit of
  measure, the barcode or the active flag creates a new export;
- the *only-once* fields (storable and tracking) cannot be changed anymore
  once the product is exported: a validation error is raised;
- the weight can still be changed after the export, without a new export.

Products with *Disable automatic EDI* (on the product or its template) are
not exported automatically. Set the context key `skip_edi_wms_product` to
change products without any export.

Adding a ready packaging to a product already exported creates a new
export. The ready packagings are exported with their product and get its *Exported on*
date, and their unit and quantity are locked then (the weight stays editable,
but is not sent again).

**Manual export.** The action *EDI Send to WMS now* (list and form of the
products) creates the exchange records of the selected products that are
ready, and runs them at once, ignoring the ETA of the exchange type when
`edi_queue_oca` is installed. A warning lists the products that are not ready.

The integration of a given WMS adds what its WMS needs (dimensions,
expiration dates...) by extending the sets of fields and the readiness
hooks of `product.product` and `product.packaging`.

**Reset of the export.** A user of the group *EDI Force send once* (implied by
*EDI Manager*) can reset the export of a product already exported with the
button *Reset WMS export* of the product form: the *Exported on* date of the
product and of its packagings is reset and the fields frozen by the export are
unlocked. Nothing is sent: the product can be changed first, and is exported
again as soon as it is ready and a tracked field is changed (or with *EDI Send
to WMS now*). The reset is logged in the chatter of the product.
