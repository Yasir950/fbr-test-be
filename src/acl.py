from typing import List

VALID_ADMINS = ["super", "invoice_generator", "reviewer", "submitter"]

ACL = {
    "admin_add_user": {
        "endpoint": "/admin/add_user",
        "summary": "Add new admin users in the system",
        "acl": ["super"]
    },
    "admin_add_client_user": {
        "endpoint": "/admin/add_client_user",
        "summary": "Add new admin client user in the system",
        "acl": ["super"]
    },
    "admin_list_user": {
        "endpoint": "/admin/list_users",
        "summary": "Get the list of the users",
        "acl": ["super"]
    },
    "admin_list_client_user": {
        "endpoint": "/admin/list_client_users",
        "summary": "Get the list of the client users",
        "acl": ["super"]
    },
    "admin_edit_user": {
        "endpoint": "/admin/edit_user",
        "summary": "Edit admin user info in the system",
        "acl": ["super"]
    },
    "admin_get_user": {
        "endpoint": "/admin/get_user",
        "summary": "Get admin user info by id from the system",
        "acl": ["super"]
    },
    "admin_delete_user": {
        "endpoint": "/admin/delete_user",
        "summary": "Delete admin user from the system",
        "acl": ["super"]
    },
    # -------------------------------------
    "client_create": {
        "endpoint": "/admin/clients/new",
        "summary": "Create a new client",
        "acl": ["super"]
    },
    "admin_get_client": {
        "endpoint": "/admin/get_client",
        "summary": "Get client info by id from the system",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "admin_get_client_mini": {
        "endpoint": "/admin/get_client_summary",
        "summary": "Get client summary info by id from the system",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "admin_list_clients": {
        "endpoint": "/admin/list_clients",
        "summary": "Get the list of the clients",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "admin_list_clients_with_managers": {
        "endpoint": "/admin/list_clients_with_managers",
        "summary": "Get the list of the clients with managers list",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "admin_client_stats": {
        "endpoint": "/admin/client-stats",
        "summary": "Get invoice statistics for a single client",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "admin_system_stats": {
        "endpoint": "/admin/system-stats",
        "summary": "Get invoice statistics system-wide (or managed clients for non-super admins)",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "client_update_sandbox_token": {
        "endpoint": "/admin/clients/update/sandbox_token",
        "summary": "Update client's sandbox token by id",
        "acl": ["super"]
    },
    "client_update_production_token": {
        "endpoint": "/admin/clients/update/production_token",
        "summary": "Update client's production token by id",
        "acl": ["super"]
    },
    "client_update_ip": {
        "endpoint": "/admin/clients/update/ip",
        "summary": "Update client's IP by id",
        "acl": ["super"]
    },
    "client_update_business_name": {
        "endpoint": "/admin/clients/update/seller_business_name",
        "summary": "Update client's sellerBusinessName by id",
        "acl": ["super"]
    },
    "client_update_province": {
        "endpoint": "/admin/clients/update/seller_province",
        "summary": "Update client's sellerProvince by id",
        "acl": ["super"]
    },
    "client_update_address": {
        "endpoint": "/admin/clients/update/seller_address",
        "summary": "Update client's sellerAddress by id",
        "acl": ["super"]
    },
    "update_client_managers": {
        "endpoint": "/admin/update-client-managers",
        "summary": "Replace managers array for a client",
        "acl": ["super"]
    },
    "client_soft_delete": {
        "endpoint": "/admin/clients/update/delete",
        "summary": "Delete client by id",
        "acl": ["super"]
    },
    # -------------------------------------
    "fbr_provinces": {
        "endpoint": "/fbr/provinces",
        "summary": "Get provinces list from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_doctypes": {
        "endpoint": "/fbr/doctypes",
        "summary": "Get doctypes list from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_hscodes": {
        "endpoint": "/fbr/hscodes",
        "summary": "Get hsc codes list from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_sroitems": {
        "endpoint": "/fbr/sroitems",
        "summary": "Get sro items list from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_transaction_types": {
        "endpoint": "/fbr/transaction_types",
        "summary": "Get transaction types list from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_uoms": {
        "endpoint": "/fbr/uoms",
        "summary": "Get uoms list from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_get_hs_uom": {
        "endpoint": "/fbr/HS_UOM",
        "summary": "Get Unit of Measurement by HS Code from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_get_reg_type": {
        "endpoint": "/fbr/get_reg_type",
        "summary": "Get fbr get reg type from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_get_sro_items": {
        "endpoint": "/fbr/get_sro_items",
        "summary": "Get sro items by sro id from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_get_sro_schedule": {
        "endpoint": "/fbr/get_sro_schedule",
        "summary": "Get sro schedule from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_sale_type_to_rate": {
        "endpoint": "/fbr/sale_type_to_rate",
        "summary": "Get sale type to rate description from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "fbr_get_dropdowns": {
        "endpoint": "/fbr/get_dropdowns",
        "summary": "Get dropdown values from FBR portal",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    # -------------------------------------
    "list_invoices": {
        "endpoint": "/admin/list-invoices",
        "summary": "List all invoices for a client",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_invoice": {
        "endpoint": "/admin/get-invoice",
        "summary": "Get invoice by database id",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "validate_sb_invoice": {
        "endpoint": "/admin/validate-sb-invoice",
        "summary": "Validate a SANDBOX invoice from the FBR.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "submit_sb_invoice": {
        "endpoint": "/admin/submit-sb-invoice",
        "summary": "Submit SANDBOX invoice to the FBR.",
        "acl": ["super", "submitter"]
    },
    "create_invoice": {
        "endpoint": "/admin/create-invoice",
        "summary": "Create invoice in the system.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "create_bulk_invoice": {
        "endpoint": "/admin/create-bulk-invoice",
        "summary": "Create bulk invoices from xlsx into the system.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "edit_invoice": {
        "endpoint": "/admin/edit-invoice",
        "summary": "Edit invoice data",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "update_invoice_status": {
        "endpoint": "/admin/update-invoice-status",
        "summary": "Update invoice status and push history entry",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "mark_invoices_as_reviewed": {
        "endpoint": "/admin/bulk-mark-reviewed",
        "summary": "Update bulk invoices status to final_review and push history entry",
        "acl": ["super", "reviewer", "submitter"]
    },
    "bulk_delete_invoices": {
        "endpoint": "/admin/bulk-delete",
        "summary": "Delete bulk invoices",
        "acl": ["super"]
    },
    "validate_invoice": {
        "endpoint": "/admin/validate-invoice",
        "summary": "Validate PRODUCTION invoice from the FBR.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "submit_invoice": {
        "endpoint": "/admin/submit-invoice",
        "summary": "Submit PRODUCTION invoice to the FBR.",
        "acl": ["super", "submitter"]
    },
    "invoice_by_scenario": {
        "endpoint": "/admin/get-invoice-by-scenario",
        "summary": "Get latest invoice_data by scenarioId",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "invoice_soft_delete": {
        "endpoint": "/admin/invoice/delete",
        "summary": "Delete invoice by id",
        "acl": ["super"]
    },
    # ------------------------------------
    "generate_client_bill": {
        "endpoint": "/admin/generate-client-bill",
        "summary": "Generate or update client bill for a given month",
        "acl": ["super"]
    },
    "list_client_bills": {
        "endpoint": "/admin/list-client-bills",
        "summary": "List all bills for a client",
        "acl": ["super"]
    },
    "update_client_bill_status": {
        "endpoint": "/admin/update-client-bill-status",
        "summary": "Update status of a client bill (PAID/UNPAID)",
        "acl": ["super"]
    },
    "client_invoices_summary": {
        "endpoint": "/admin/client-invoices-summary",
        "summary": "Client invoices summary for billing section",
        "acl": ["super"]
    },
    # --------------------------------------
    "queue_invoices": {
        "endpoint": "/admin/queue-invoices",
        "summary": "Queue a list of invoices for bulk submission to FBR.",
        "acl": ["super", "submitter"]
    },
    "get_submission_job_status": {
        "endpoint": "/admin/submission-job/{job_id}",
        "summary": "Get the real-time status and progress of a submission job.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_client_submission_jobs": {
        "endpoint": "/admin/submission-jobs/client/{client_id}",
        "summary": "Get the history of all submission jobs for a specific client.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_active_submission_jobs": {
        "endpoint": "/admin/submission-jobs/active",
        "summary": "Get all currently 'in_progress' submission jobs.",
        # Typically for super admins to monitor the system
        "acl": ["super", "submitter"]
    },
    # --------------REPORTING----------
    "get_client_customers": {
        "endpoint": "/admin/client/customers",
        "summary": "Get a unique list of all customers (buyers) for a specific client.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_sales_tax_report": {
        "endpoint": "/admin/reports/sales-tax-applicable",
        "summary": "Get a report of total sales tax applicable, grouped by customer.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_withholding_tax_report": {
        "endpoint": "/admin/reports/sales-tax-withheld",
        "summary": "Get a report of total sales tax withheld, grouped by customer.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_comprehensive_sales_report": {
        "endpoint": "/admin/reports/comprehensive-sales",
        "summary": "Get a comprehensive sales report summing multiple value fields, grouped by customer.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_comprehensive_hs_code_report": {
        "endpoint": "/admin/reports/comprehensive-hs-code",
        "summary": "Get a comprehensive sales report summing multiple fields, grouped by HS Code.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_customer_wise_ledger_report": {
        "endpoint": "/admin/reports/customer-ledger",
        "summary": "Get a detailed, item-by-item ledger for selected customers.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_client_hs_codes": {
        "endpoint": "/admin/client/hs-codes",
        "summary": "Get a unique, sorted list of all HS Codes ever used by a specific client.",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    # -------------- SUBSCRIPTIONS / PACKAGES ----------
    "list_packages": {
        "endpoint": "/packages",
        "summary": "List available subscription packages",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "get_package": {
        "endpoint": "/packages/{package_id}",
        "summary": "Get a single subscription package by id",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "create_package": {
        "endpoint": "/admin/packages/new",
        "summary": "Create a new subscription package",
        "acl": ["super"]
    },
    "update_package": {
        "endpoint": "/admin/packages/update",
        "summary": "Update a subscription package",
        "acl": ["super"]
    },
    "upgrade_subscription": {
        "endpoint": "/admin/subscriptions/upgrade",
        "summary": "Upgrade a client's subscription (admin only)",
        "acl": ["super"]
    },
    # -------------- ONBOARDING / ACCOUNT STATUS ----------
    "my_account_status": {
        "endpoint": "/my-account-status",
        "summary": "Get the current user's onboarding / subscription status",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "select_package": {
        "endpoint": "/select-package",
        "summary": "Self-service: select a package and generate a 1-Bill voucher",
        "acl": ["super", "submitter"]
    },
    "upgrade_package": {
        "endpoint": "/upgrade-package",
        "summary": "Self-service: top up quota on the active subscription",
        "acl": ["super", "submitter"]
    },
    "self_select_package": {                       # was "select_package"
        "endpoint": "/select-package",
        "summary": "Self-service: select a package and generate a 1-Bill voucher",
        "acl": ["super", "submitter"]
    },
    "delete_package": {
        "endpoint": "/admin/packages/delete",
        "summary": "Deactivate a subscription package",
        "acl": ["super"]
    },
    "get_client_subscription": {
        "endpoint": "/admin/client-subscription",
        "summary": "Get the active/latest subscription for a client",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "list_client_subscriptions": {
        "endpoint": "/admin/client-subscriptions",
        "summary": "List all subscriptions for a client",
        "acl": ["super", "invoice_generator", "reviewer", "submitter"]
    },
    "generate_clink_payment": {
        "endpoint": "/admin/payments/generate",
        "summary": "Admin: generate a 1-Bill payment voucher for a client",
        "acl": ["super"]
    },

}


# Get ACL by ID
def get_acl_by_id(acl_id: str) -> List[str]:
    return ACL[acl_id]["acl"]
