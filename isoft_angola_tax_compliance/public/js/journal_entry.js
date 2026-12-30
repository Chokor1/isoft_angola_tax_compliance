// The second date of a journal (SAF-T) is typed as text: YYYY-MM-DD.
frappe.ui.form.on("Journal Entry", {
	validate(frm) {
		if (frm.doc.use_custom_date && !/^\d{4}-\d{2}-\d{2}$/.test(frm.doc.custom_date || "")) {
			frm.set_value("custom_date", "");
			frappe.msgprint(__("Invalid custom date format. Please use the format YYYY-MM-DD."));
		}
	},
});
