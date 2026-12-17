// Copyright (c) 2026, dev@upande.com and contributors
// For license information, please see license.txt

frappe.ui.form.on("Goods Receipt Note", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.status === "Closed") return;
		frm.add_custom_button(__("Close GRN"), () => {
			frappe.confirm(
				__("Close {0}? Rejects go to stock and any kg left over is written off as shrinkage.", [frm.doc.name]),
				() =>
					frappe
						.call({ method: "upande_avocado.close_grn", args: { grn: frm.doc.name }, freeze: true })
						.then((r) => {
							const m = r.message || {};
							if (m.error) frappe.msgprint(m.error);
							else frappe.show_alert({ message: __("GRN closed (variance {0} kg)", [m.variance_kg]), indicator: "green" });
							frm.reload_doc();
						})
			);
		});
	},
});
