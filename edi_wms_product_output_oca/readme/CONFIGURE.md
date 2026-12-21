The products are exported with the exchange types of the active global EDI
configurations (*EDI > Configuration > Configurations*) of the *Product
Variant* model with the trigger *WMS product export*. The module of a WMS
integration ships one for its exchange type: archive it, or archive its
exchange type, to stop exporting the products.

The WMS identifies every unit of measure by its UNECE code. Set the *UNECE
Code* (`uom_unece`) of the units of measure used by the products, under
*Inventory > Configuration > Units of Measure*.

A packaging has no unit of measure of its own: set its *UNECE Code* by hand
on the packaging (for example `CT` for a carton). A packaging without it is
not *WMS Ready*.

The *UNECE Packaging Level* (the level of the packaging in the hierarchy
expected by the WMS: each, inner pack, case, pallet...) is set by hand on
each packaging, independently of its unit.
