Decide when the products are sent to a warehouse management system (WMS)
through the EDI framework (output only), and what is frozen once they are.

It provides what every WMS product export shares:

- the fields watched on `product.product`: a change of one of them may
  create an exchange record (a WMS integration extends the sets);
- the readiness for the first export: a product is sent once everything the
  WMS needs is filled (required fields, weight and tracking);
- the fields frozen once exported (*only-once* fields), kept safe by a
  constraint;
- the packagings ready for the WMS (*WMS Ready*) and already exported
  (*Exported on*), with the UNECE code and the packaging level of their unit;
- the *EDI Send to WMS now* action and the *Reset WMS export* button.

The payload and the way it is sent belong to the module of the WMS
integration: this module only creates the exchange records.
