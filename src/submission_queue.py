from datetime import datetime

from fastapi import HTTPException, Depends
from src import api_models, request_models, mongo_storage, fbr, middlewares
from src.constants import SUBMISSION_JOBS_CN, INVOICES_CN, CLIENTS_CN


def get_client_details(client_id: str) -> api_models.Client:
    client_doc = mongo_storage.get_doc_by_id(collection_name=CLIENTS_CN, doc_id=client_id)
    if not client_doc:
        raise HTTPException(status_code=400, detail="No client found")

    return api_models.Client.transform(self=client_doc)


def update_invoice_status(invoice_id: str, user_id: str, request: request_models.InvoiceStatusUpdateRequest = None):
    now = datetime.utcnow()
    history_entry = {
        "status": request.status,
        "timestamp": now,
        "comments": request.comments or "",
        "user": {"id": user_id, "type": "admin"}
    }

    update_query = {
        "$set": {"status": request.status},
        "$push": {"history": history_entry}
    }

    modified = mongo_storage.update_doc(INVOICES_CN, invoice_id, update=update_query)

    if not modified:
        raise HTTPException(status_code=404, detail="Invoice not found or no change applied")

    return api_models.OperationSuccessful(detail="Invoice status updated")


async def process_submission_job(job_id: str):
    """
    (Async) The background worker that processes a bulk submission job.
    This function is NOT an endpoint and is called by a BackgroundTask.
    """
    print(f"Starting background processing for job_id: {job_id}")

    # 1. Fetch Job and Update Status to 'in_progress'
    job = mongo_storage.get_doc_by_id(SUBMISSION_JOBS_CN, job_id)
    if not job:
        print(f"Error: Job {job_id} not found.")
        return

    mongo_storage.update_doc(SUBMISSION_JOBS_CN, job_id, {
        "status": api_models.JobStatus.IN_PROGRESS,
        "started_at": datetime.utcnow()
    })

    # 2. Fetch Client Details and Token
    try:
        client = get_client_details(client_id=job["client_id"])
        if not client.productionToken:
            raise ValueError("Production token not found for the client.")
    except Exception as e:
        mongo_storage.update_doc(SUBMISSION_JOBS_CN, job_id, {
            "status": api_models.JobStatus.FAILED,
            "finished_at": datetime.utcnow()
        })
        # Optionally, mark all invoices in the job as failed.
        print(f"Job {job_id} failed: {e}")
        return

    # 3. Process Invoices Sequentially
    for invoice_id in job["invoice_ids"]:
        try:
            invoice_doc = mongo_storage.get_doc_by_id(INVOICES_CN, invoice_id)
            invoice_data_model = request_models.SaveInvoiceRequest(**invoice_doc["invoice_data"])

            # a. Validate with FBR does not work at this time. An invalid auth error come every time with production token.
            # val_resp = await fbr.validate_invoice_data(invoice=invoice_data_model, auth_token=client.productionToken)  # validation works with sandbox token now.
            # if str(val_resp.get("validationResponse", {}).get("status", "")).upper() == "INVALID":
            #     mongo_storage.update_doc(collection_name=INVOICES_CN, doc_id=invoice_id, content={"error": str(val_resp.get("validationResponse", {}))})
            #     raise ValueError(f"FBR submission failed validation: {str(val_resp.get('validationResponse', {}))}")

            # dummy response for bulk submit test.
            # {
            #     "invoiceNumber": "7000007DI1747119701593",
            #     "dated": "2025-05-13 12:01:41",
            #     "validationResponse": {
            #         "statusCode": "00",
            #         "status": "Valid",
            #         "error": "",
            #         "invoiceStatuses": [
            #             {
            #                 "itemSNo": "1",
            #                 "statusCode": "00",
            #                 "status": "Valid",
            #                 "invoiceNo": "7000007DI1747119701593-1",
            #                 "errorCode": "",
            #                 "error": ""
            #             }
            #         ]
            #     }
            # }

            # b. Submit to FBR
            response = await fbr.submit_invoice_data(invoice=invoice_data_model, auth_token=client.productionToken, endpoint="postinvoicedata")

            # c. Check FBR's own validation within the submission response
            if str(response.get("validationResponse", {}).get("status", "")).upper() == "INVALID":
                raise ValueError(f"FBR submission failed validation: {str(response.get('validationResponse', {}))}")

            # d. Success Case
            mongo_storage.update_doc(INVOICES_CN, invoice_id, {"response": response, "error": None})
            update_invoice_status(invoice_id=invoice_id, request=request_models.InvoiceStatusUpdateRequest(status="submitted", comments="Submitted to FBR via bulk job."), user_id=job["submitted_by"])
            mongo_storage.update_job_progress(job_id, success_id=invoice_id)

        except Exception as e:
            # e. Failure Case
            error_message = str(e)
            mongo_storage.update_doc(INVOICES_CN, invoice_id, {"error": error_message})
            failed_info = {
                "invoice_id": invoice_id,
                "error_message": error_message,
                "timestamp": datetime.utcnow()
            }
            mongo_storage.update_job_progress(job_id, failed_info=failed_info)

    # 4. Finalize Job
    mongo_storage.update_doc(SUBMISSION_JOBS_CN, job_id, {
        "status": api_models.JobStatus.COMPLETED,
        "finished_at": datetime.utcnow()
    })
    print(f"Finished background processing for job_id: {job_id}")
