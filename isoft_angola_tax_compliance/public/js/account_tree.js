// Chart of Accounts: "Add Child" starts from the parent's own number, ready to be completed.
(() => {
	const settings = frappe.treeview_settings["Account"];
	if (!settings) return;

	const button = (settings.toolbar || []).find((b) => b.label === __("Add Child"));
	const number = (settings.fields || []).find((f) => f.fieldname === "account_number");
	if (!button || !number || button.isoft_number) return;

	const add_child = button.click;
	button.isoft_number = true;
	button.click = function (node, btn) {
		const parent = settings.treeview && settings.treeview.tree && settings.treeview.tree.get_selected_node();
		const match = String((parent && !parent.is_root && parent.data && parent.data.value) || "").match(/^\d[\d.]*/);
		number.default = match ? match[0] : "";
		return add_child.call(this, node, btn);
	};
})();
