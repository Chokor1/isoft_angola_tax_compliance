// Credit and debit notes: VAT goes to the Tax Return Account of the Item Tax Template.
// A new return arrives with the tax rows of the original invoice, so they are rebuilt from
// the items; changing the template of a line asks for the return account too.
// Server side: item_tax_returns.py.
$(document).on("app_ready", function () {
	const proto = window.erpnext && erpnext.TransactionController && erpnext.TransactionController.prototype;
	if (!proto || proto._isoft_item_tax_returns) return;
	proto._isoft_item_tax_returns = true;

	const is_return = (doc) => ["Sales Invoice", "Purchase Invoice"].includes(doc.doctype) && cint(doc.is_return) === 1;

	function load(controller, item) {
		const frm = controller.frm;
		return frm.call({
			method: "erpnext.stock.get_item_details.get_item_tax_map",
			args: {
				company: frm.doc.company,
				item_tax_template: item.item_tax_template,
				as_json: 1,
				is_return: 1,
			},
			callback(r) {
				if (r.exc) return;
				item.item_tax_rate = r.message;
				controller.add_taxes_from_item_tax_template(item.item_tax_rate);
				controller.calculate_taxes_and_totals();
			},
		});
	}

	const refresh = proto.refresh;
	proto.refresh = function () {
		const doc = this.frm.doc;
		if (doc.docstatus === 0 && doc.__islocal && is_return(doc)) {
			doc.taxes = [];
			this.frm.refresh_field("taxes");
			(doc.items || []).forEach((item) => {
				if (this.frm.updating_party_details) return;
				if (item.item_tax_template) {
					load(this, item);
				} else {
					item.item_tax_rate = "{}";
					this.calculate_taxes_and_totals();
				}
			});
		}
		return refresh.apply(this, arguments);
	};

	const item_tax_template = proto.item_tax_template;
	proto.item_tax_template = function (doc, cdt, cdn) {
		const item = frappe.get_doc(cdt, cdn);
		if (!is_return(this.frm.doc) || !item.item_tax_template || this.frm.updating_party_details) {
			return item_tax_template.apply(this, arguments);
		}
		return load(this, item);
	};
});
