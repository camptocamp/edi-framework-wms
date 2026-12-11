**Automatic export on save.** When a product is created or changed, the
module looks at the changed fields:

- the *first export* is created as soon as the product is ready: name,
  internal reference, unit of measure, weight, dimensions and their unit,
  storable, tracking and use expiration date are set (the expiration time and
  the use time too, for a lot tracked product with expiration dates);
- once exported, a change of the name, the internal reference, the unit of
  measure, the barcode, the expiration time, the use time or the active
  flag creates a new export;
- the *only-once* fields (storable, tracking, use expiration date, dimensions
  and their unit) cannot be changed anymore once the product is exported: a
  validation error is raised;
- the weight can still be changed after the export, without a new export.

Products with *Disable automatic EDI* (on the product or its template) are
not exported automatically. Set the context key `skip_edi_wms_product` to
change products without any export.

Adding a ready packaging to a product already exported creates a new
export. The packagings sent are flagged *WMS Synced*, and their unit and
quantity are locked then (the dimensions and the weight stay editable, but
are not sent again). An administrator can uncheck *WMS Synced* to unlock a
packaging and send it again.

**Manual export.** The action *Send to WMS now* (list and form of the
products) creates the exchange records of the selected products that are
ready, and runs them at once, ignoring the ETA of the exchange type. A
warning lists the products that are not ready.
