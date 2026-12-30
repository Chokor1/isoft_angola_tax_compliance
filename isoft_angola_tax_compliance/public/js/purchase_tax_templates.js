// Purchases: every tax template of the company can be chosen on a line, not only the
// ones listed on the item. The supplier's VAT rate is not always the item's own.
["Purchase Invoice", "Purchase Receipt"].forEach((doctype) => {
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			frm.set_query("item_tax_template", "items", () => ({
				filters: { company: frm.doc.company, disabled: 0 },
			}));
		},
	});
});
