A WMS works from the lists of transfers and batches the warehouse sends: a
record sent twice would be handled twice, and a record changed after it
was sent leaves the WMS and Odoo out of sync. The rules of this module
keep both sides aligned.
