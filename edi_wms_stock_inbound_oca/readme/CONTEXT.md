A WMS reports what it did on the goods in its own messages, which are not the
Odoo transfers. The content of a message must be kept apart from the
processing: it can be wrong, arrive in any order, or fail for one line and
not for the others. This module keeps every reported line as a record with
its error, so that it can be seen, fixed and processed again.
