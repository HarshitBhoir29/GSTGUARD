import io
import os
from datetime import datetime, timedelta
from typing import List

import bcrypt
import pandas as pd
from bson import ObjectId
from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from database import get_db
import gst_parser
import models

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

SECRET_KEY = "supersecretkey_for_gst_guard"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60


def verify_password(plain_password, hashed_password):
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))


def get_password_hash(password):
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def create_access_token(data: dict, expires_delta: timedelta):
    to_encode = data.copy()
    expire = datetime.utcnow() + expires_delta
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def get_current_user(token: str = Depends(oauth2_scheme), db=Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    user = await db.users.find_one({"username": username})
    if user is None:
        raise credentials_exception
    return user


load_dotenv()

app = FastAPI(title="GST Guard API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    return {"message": "Welcome to the GST Guard FastApi Backend"}


@app.post("/login", response_model=models.Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db=Depends(get_db)):
    user = await db.users.find_one({"username": form_data.username})
    if not user:
        if form_data.username == "demo@gstguard.com" and form_data.password == "password123":
            hashed_pw = get_password_hash("password123")
            user_doc = {"username": "demo@gstguard.com", "hashed_password": hashed_pw}
            await db.users.insert_one(user_doc)
            user = user_doc
        elif form_data.username == "harshit@gmail.com" and form_data.password == "123456":
            hashed_pw = get_password_hash("123456")
            user_doc = {"username": "harshit@gmail.com", "hashed_password": hashed_pw}
            await db.users.insert_one(user_doc)
            user = user_doc
        elif form_data.username == "aarav@gmail.com" and form_data.password == "aarav":
            hashed_pw = get_password_hash("aarav")
            user_doc = {"username": "aarav@gmail.com", "hashed_password": hashed_pw}
            await db.users.insert_one(user_doc)
            user = user_doc
        else:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")

    if not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(data={"sub": user["username"]}, expires_delta=access_token_expires)
    return {"access_token": access_token, "token_type": "bearer"}


@app.post("/upload")
async def upload_gst_document(
    request: Request,
    files: List[UploadFile] = File(...),
    client_name: str = Form("TechCorp Solutions"),
    doc_type: str = Form("auto"),
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    if len(files) >= 2:
        content1 = await files[0].read()
        content2 = await files[1].read()
        try:
            parsed1 = gst_parser.parse_gst_document(files[0].filename, content1, requested_type="auto")
            parsed2 = gst_parser.parse_gst_document(files[1].filename, content2, requested_type="auto")
            recon = gst_parser.reconcile_two_documents(parsed1, parsed2)
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to reconcile files: {str(e)}")

        summary = recon["summary"]
        await db.draft_3b.update_one(
            {"client_name": client_name, "month_year": "March 2026"},
            {
                "$set": {
                    "itc_igst": summary["eligible_igst"],
                    "itc_cgst": summary["eligible_cgst"],
                    "itc_sgst": summary["eligible_sgst"],
                },
                "$setOnInsert": {
                    "client_name": client_name,
                    "month_year": "March 2026",
                    "out_taxable_value": 0.0,
                    "out_igst": 0.0,
                    "out_cgst": 0.0,
                    "out_sgst": 0.0,
                    "created_at": datetime.utcnow(),
                },
            },
            upsert=True,
        )

        report_name = f"Recon: {files[0].filename} vs {files[1].filename}"
        db_report = models.GSTReport(
            client_name=client_name,
            filename=report_name,
            doc_category="reconciliation",
            rows_processed=recon["rows_processed"],
            status=recon["status"],
            message=f"Reconciled {summary['matched_count']} matched invoices and detected {summary['issues_count']} discrepancies.",
            summary=summary,
            findings=recon["findings"],
        )
        result = await db.gst_reconciliation_reports.insert_one(db_report.model_dump())

        return {
            "report_id": str(result.inserted_id),
            "filename": report_name,
            "doc_category": "reconciliation",
            "status": recon["status"],
            "rows_processed": recon["rows_processed"],
            "size_bytes": len(content1) + len(content2),
            "message": db_report.message,
            "summary": summary,
            "findings": recon["findings"],
        }

    file = files[0]
    content = await file.read()
    file_size = len(content)

    try:
        parsed = gst_parser.parse_gst_document(file.filename, content, requested_type=doc_type)
        analysis = gst_parser.analyze_single_document(parsed)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process document: {str(e)}")

    summary = analysis["summary"]
    detected_type = analysis["doc_type"]
    findings = analysis["findings"]

    if analysis["rows_processed"] > 0:
        if detected_type == "gstr1":
            set_fields = {
                "out_taxable_value": summary["taxable_value"],
                "out_igst": summary["igst"],
                "out_cgst": summary["cgst"],
                "out_sgst": summary["sgst"],
            }
            defaults = {"itc_igst": 0.0, "itc_cgst": 0.0, "itc_sgst": 0.0}
        elif detected_type == "gstr3b" and parsed.get("gstr3b_totals"):
            set_fields = parsed["gstr3b_totals"]
            defaults = {}
        else:
            set_fields = {
                "itc_igst": summary["eligible_igst"],
                "itc_cgst": summary["eligible_cgst"],
                "itc_sgst": summary["eligible_sgst"],
            }
            defaults = {"out_taxable_value": 0.0, "out_igst": 0.0, "out_cgst": 0.0, "out_sgst": 0.0}

        set_on_insert = {"client_name": client_name, "month_year": "March 2026", "created_at": datetime.utcnow(), **defaults}
        await db.draft_3b.update_one(
            {"client_name": client_name, "month_year": "March 2026"},
            {"$set": set_fields, "$setOnInsert": set_on_insert},
            upsert=True,
        )

    db_report = models.GSTReport(
        client_name=client_name,
        filename=file.filename,
        doc_category=detected_type,
        rows_processed=analysis["rows_processed"],
        status=analysis["status"],
        message=f"Processed {analysis['rows_processed']} records from {summary['doc_type']}. Found {len(findings)} review items.",
        summary=summary,
        findings=findings,
    )

    result = await db.gst_reconciliation_reports.insert_one(db_report.model_dump())

    return {
        "report_id": str(result.inserted_id),
        "filename": file.filename,
        "doc_category": detected_type,
        "size_bytes": file_size,
        "rows_processed": analysis["rows_processed"],
        "status": analysis["status"],
        "message": db_report.message,
        "summary": summary,
        "findings": findings,
    }


@app.get("/clients")
async def get_clients(db=Depends(get_db)):
    clients = await db.clients.find().to_list(100)

    if not clients:
        dummy_clients = [
            {"name": "TechCorp Solutions", "gstin": "27AAACT4221K1Z8", "email": "finance@techcorp.in", "phone": "9876543210", "status": "active"},
            {"name": "Alpha Industries", "gstin": "27BBBBV1234H1Z5", "email": "accounts@alpha.in", "phone": "9988776655", "status": "active"},
            {"name": "Global Traders", "gstin": "27CCCCD5678Q1Z9", "email": "tax@globaltraders.in", "phone": "9123456780", "status": "active"},
            {"name": "Nexus Logistics", "gstin": "27DDDDE9012R1Z1", "email": "billing@nexuslogistic.in", "phone": "9345678901", "status": "active"},
            {"name": "Zenith Manufacturing", "gstin": "27EEEEF3456S1Z2", "email": "accounts@zenithmfg.in", "phone": "9567890123", "status": "active"},
            {"name": "Pioneer Retail", "gstin": "27FFFFG7890T1Z3", "email": "gst@pioneerretail.in", "phone": "9789012345", "status": "active"},
            {"name": "Stellar Services", "gstin": "27GGGGH1234U1Z4", "email": "finance@stellarservices.in", "phone": "9890123456", "status": "active"},
        ]
        await db.clients.insert_many(dummy_clients)
        clients = await db.clients.find().to_list(100)

    for c in clients:
        c["_id"] = str(c["_id"])
    return clients


@app.get("/reminders")
async def get_reminders(client_name: str = None, db=Depends(get_db)):
    query = {"client_name": client_name} if client_name else {}
    reminders = await db.reminders.find(query).to_list(100)

    if not reminders:
        if client_name == "Alpha Industries":
            dummy_reminders = [{"client_name": "Alpha Industries", "document_type": "Sales Register (GSTR-1)", "target_date": "10 Apr 2026", "status": "Due Today", "action_type": "Email"}]
        else:
            dummy_reminders = [
                {"client_name": client_name or "TechCorp Solutions", "document_type": "Purchase Register (GSTR-2)", "target_date": "08 Apr 2026", "status": "Overdue", "action_type": "WhatsApp"},
                {"client_name": client_name or "TechCorp Solutions", "document_type": "Sales Register", "target_date": "10 Apr 2026", "status": "Complete", "action_type": "None"},
            ]
        await db.reminders.insert_many(dummy_reminders)
        reminders = await db.reminders.find(query).to_list(100)

    for r in reminders:
        r["_id"] = str(r["_id"])
    return reminders


@app.get("/dashboard-stats")
async def get_dashboard_stats(client_name: str = None, db=Depends(get_db)):
    query = {"client_name": client_name} if client_name else {}
    stats = await db.dashboard_stats.find_one(query)

    if not stats:
        if client_name == "Alpha Industries":
            dummy_stats = {"client_name": "Alpha Industries", "total_clients": 7, "returns_filed": 12, "pending_mismatches": 2, "avg_payable": "₹15.2K"}
        elif client_name == "Global Traders":
            dummy_stats = {"client_name": client_name, "total_clients": 7, "returns_filed": 48, "pending_mismatches": 1, "avg_payable": "₹9.1K"}
        elif client_name == "Nexus Logistics":
            dummy_stats = {"client_name": client_name, "total_clients": 7, "returns_filed": 72, "pending_mismatches": 4, "avg_payable": "₹65.0K"}
        elif client_name == "Zenith Manufacturing":
            dummy_stats = {"client_name": client_name, "total_clients": 7, "returns_filed": 120, "pending_mismatches": 0, "avg_payable": "₹140.5K"}
        elif client_name == "Pioneer Retail":
            dummy_stats = {"client_name": client_name, "total_clients": 7, "returns_filed": 36, "pending_mismatches": 5, "avg_payable": "₹22.3K"}
        elif client_name == "Stellar Services":
            dummy_stats = {"client_name": client_name, "total_clients": 7, "returns_filed": 15, "pending_mismatches": 0, "avg_payable": "₹4.5K"}
        else:
            dummy_stats = {"client_name": client_name or "TechCorp Solutions", "total_clients": 7, "returns_filed": 218, "pending_mismatches": 0, "avg_payable": "₹0"}

        await db.dashboard_stats.insert_one(dummy_stats)
        stats = await db.dashboard_stats.find_one(query)

    client_count = await db.clients.count_documents({})
    if client_count > 0:
        stats["total_clients"] = client_count

    if client_name:
        report_query = (
            {"$or": [{"client_name": client_name}, {"client_name": {"$exists": False}}]}
            if client_name == "TechCorp Solutions"
            else {"client_name": client_name}
        )
        reports = await db.gst_reconciliation_reports.find(report_query).to_list(100)
        if reports:
            stats["pending_mismatches"] = sum(len(r.get("findings") or []) for r in reports)
        draft = await db.draft_3b.find_one({"client_name": client_name, "month_year": "March 2026"})
        if draft:
            out_total = draft.get("out_igst", 0) + draft.get("out_cgst", 0) + draft.get("out_sgst", 0)
            itc_total = draft.get("itc_igst", 0) + draft.get("itc_cgst", 0) + draft.get("itc_sgst", 0)
            net_pay = max(0.0, out_total - itc_total)
            if out_total > 0 or itc_total > 0:
                if net_pay >= 100000:
                    stats["avg_payable"] = f"₹{net_pay/100000:.2f}L"
                elif net_pay >= 1000:
                    stats["avg_payable"] = f"₹{net_pay/1000:.1f}K"
                else:
                    stats["avg_payable"] = f"₹{net_pay:,.0f}"

    if stats and "_id" in stats:
        stats["_id"] = str(stats["_id"])
    return stats


@app.get("/draft-3b")
async def get_draft_3b(client_name: str = "TechCorp Solutions", month_year: str = "March 2026", db=Depends(get_db)):
    draft = await db.draft_3b.find_one({"client_name": client_name, "month_year": month_year})

    if not draft:
        empty_draft = models.Draft3B(client_name=client_name, month_year=month_year)
        await db.draft_3b.insert_one(empty_draft.model_dump())
        draft = await db.draft_3b.find_one({"client_name": client_name, "month_year": month_year})

    draft["_id"] = str(draft["_id"])
    return draft


@app.get("/reports")
async def get_reports(client_name: str = None, db=Depends(get_db)):
    query = {}
    if client_name:
        if client_name == "TechCorp Solutions":
            query = {"$or": [{"client_name": client_name}, {"client_name": {"$exists": False}}]}
        else:
            query = {"client_name": client_name}
    reports = await db.gst_reconciliation_reports.find(query).sort("created_at", -1).to_list(100)
    for r in reports:
        r["_id"] = str(r["_id"])
    return reports


@app.delete("/reports/{report_id}")
async def delete_report(report_id: str, db=Depends(get_db), current_user=Depends(get_current_user)):
    try:
        result = await db.gst_reconciliation_reports.delete_one({"_id": ObjectId(report_id)})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Report not found")
        return {"status": "success", "message": "Report deleted successfully"}
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Report ID")


@app.get("/export-errors")
async def export_errors(client_name: str = None, db=Depends(get_db)):
    query = {"client_name": client_name} if client_name else {}
    reports = await db.gst_reconciliation_reports.find(query).sort("created_at", -1).to_list(100)
    all_findings = []
    for r in reports:
        if r.get("findings"):
            for f in r["findings"]:
                all_findings.append({
                    "Client": r.get("client_name", ""),
                    "File": r.get("filename"),
                    "Invoice_No": f.get("invoice_no", "-"),
                    "Party_Name": f.get("party_name", "-"),
                    "GSTIN": f.get("gstin", ""),
                    "Portal_ITC": f.get("portal_itc", 0.0),
                    "Books_ITC": f.get("books_itc", 0.0),
                    "Difference": f.get("difference", 0.0),
                    "Type": f.get("type"),
                    "Severity": f.get("severity", "warning"),
                    "Description": f.get("description"),
                    "Report_Date": r.get("created_at"),
                })

    df = pd.DataFrame(all_findings)
    if df.empty:
        df = pd.DataFrame([{"Message": "No mismatches found."}])

    stream = io.StringIO()
    df.to_csv(stream, index=False)

    response = StreamingResponse(iter([stream.getvalue()]), media_type="text/csv")
    response.headers["Content-Disposition"] = "attachment; filename=mismatch_report.csv"
    return response


def send_mock_notification(client_name: str, doc_type: str, action: str):
    print(f"BACKGROUND TASK: Sending {action} to {client_name} for missing {doc_type}")


@app.post("/trigger-reminders")
async def trigger_reminders(background_tasks: BackgroundTasks, db=Depends(get_db)):
    reminders = await db.reminders.find({"status": {"$in": ["Overdue", "Due Today"]}}).to_list(100)
    for r in reminders:
        background_tasks.add_task(send_mock_notification, r["client_name"], r["document_type"], r["action_type"])
        await db.reminders.update_one({"_id": r["_id"]}, {"$set": {"status": "Notification Sent"}})
    return {"message": f"Successfully queued {len(reminders)} client reminders via background worker!"}


@app.get("/export-draft-3b-pdf")
async def export_draft_3b_pdf(client_name: str = "TechCorp Solutions", month_year: str = "March 2026", db=Depends(get_db)):
    draft = await db.draft_3b.find_one({"client_name": client_name, "month_year": month_year})
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 750, f"GSTR-3B Auto-Draft: {client_name}")
    c.setFont("Helvetica", 12)
    c.drawString(50, 730, f"Period: {month_year}")

    c.drawString(50, 690, "3.1 Details of Outward Supplies:")
    c.drawString(70, 670, f"Total Taxable Value: INR {draft.get('out_taxable_value', 0):.2f}")
    c.drawString(70, 650, f"IGST: INR {draft.get('out_igst', 0):.2f}")
    c.drawString(70, 630, f"CGST/SGST: INR {draft.get('out_cgst', 0):.2f} / {draft.get('out_sgst', 0):.2f}")

    c.drawString(50, 590, "4. Eligible ITC:")
    c.drawString(70, 570, f"IGST: INR {draft.get('itc_igst', 0):.2f}")
    c.drawString(70, 550, f"CGST/SGST: INR {draft.get('itc_cgst', 0):.2f} / {draft.get('itc_sgst', 0):.2f}")

    net = (draft.get('out_igst', 0) + draft.get('out_cgst', 0) + draft.get('out_sgst', 0)) - (draft.get('itc_igst', 0) + draft.get('itc_cgst', 0) + draft.get('itc_sgst', 0))
    c.drawString(50, 510, f"Net Payable: INR {max(0, net):.2f}")

    c.save()
    buffer.seek(0)

    response = StreamingResponse(buffer, media_type="application/pdf")
    response.headers["Content-Disposition"] = 'attachment; filename="draft_gstr3b.pdf"'
    return response


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
