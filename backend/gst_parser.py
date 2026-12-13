import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")

COLUMN_ALIASES: Dict[str, List[str]] = {
    "gstin": [
        "gstin of supplier", "gstin/uin of recipient", "supplier gstin", "recipient gstin",
        "party gstin", "gstin/uin", "gstin", "ctin", "vendor gstin", "customer gstin"
    ],
    "party_name": [
        "trade/legal name of the supplier", "trade/legal name", "receiver name",
        "party name", "supplier name", "vendor name", "customer name", "legal name",
        "trade name", "name of supplier", "name of party", "particulars"
    ],
    "invoice_no": [
        "invoice number", "invoice no.", "invoice no", "inv no", "doc no",
        "document number", "bill no", "voucher no", "note number", "inum"
    ],
    "invoice_date": [
        "invoice date", "doc date", "document date", "bill date", "date", "idt", "note date"
    ],
    "invoice_value": [
        "invoice value", "total invoice value", "total value", "gross amount",
        "bill amount", "note value", "val"
    ],
    "taxable_value": [
        "taxable value", "taxable amount", "assessable value", "txval"
    ],
    "igst": [
        "integrated tax", "igst amount", "igst", "iamt"
    ],
    "cgst": [
        "central tax", "cgst amount", "cgst", "camt"
    ],
    "sgst": [
        "state/ut tax", "state tax", "sgst/utgst", "sgst amount", "sgst", "samt"
    ],
    "cess": [
        "cess amount", "cess", "csamt"
    ],
    "itc_avail": [
        "itc availability", "itc available", "itc eligibility", "itcavl"
    ],
}


def _clean_header(col: Any) -> str:
    text = str(col).replace("\n", " ").replace("\r", " ").strip().lower()
    for token in ["(₹)", "(rs.)", "(rs)", "(inr)", "₹"]:
        text = text.replace(token, "")
    return re.sub(r"\s+", " ", text).strip()


def _to_float(val: Any) -> float:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = re.sub(r"[₹,\s]", "", str(val)).replace("Rs.", "").replace("INR", "").strip()
    if cleaned in ("", "-", "nan", "none", "null"):
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _clean_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    s = str(val).strip()
    return "" if s.lower() in ("nan", "none", "null") else s


def _score_header_row(row_values: List[Any]) -> int:
    cleaned = {_clean_header(v) for v in row_values if _clean_str(v)}
    score = 0
    for aliases in COLUMN_ALIASES.values():
        if any(alias in cleaned for alias in aliases):
            score += 1
    return score


def _find_best_dataframe_from_excel(content: bytes) -> pd.DataFrame:
    xls = pd.ExcelFile(io.BytesIO(content))
    preferred_order = sorted(
        xls.sheet_names,
        key=lambda s: (
            0 if s.strip().lower() in ("b2b", "b2ba", "cdnr", "gstr2b", "gstr-2b", "purchase", "sales", "invoices") else 1,
            1 if "read" in s.lower() or "help" in s.lower() else 0,
        ),
    )
    best_df: Optional[pd.DataFrame] = None
    best_score = -1

    for sheet in preferred_order:
        raw = xls.parse(sheet, header=None, nrows=20)
        if raw.empty:
            continue
        header_idx = 0
        sheet_best_score = 0
        for idx in range(min(15, len(raw))):
            sc = _score_header_row(raw.iloc[idx].tolist())
            if sc > sheet_best_score:
                sheet_best_score = sc
                header_idx = idx
        if sheet_best_score > best_score:
            best_score = sheet_best_score
            best_df = xls.parse(sheet, header=header_idx)
            if best_score >= 4:
                break

    if best_df is None:
        return pd.read_excel(io.BytesIO(content))
    return best_df


def _read_csv_with_header_scan(content: bytes) -> pd.DataFrame:
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = content.decode("utf-8", errors="replace")

    preview = pd.read_csv(io.StringIO(text), header=None, nrows=15)
    header_idx = 0
    best_score = 0
    for idx in range(min(12, len(preview))):
        sc = _score_header_row(preview.iloc[idx].tolist())
        if sc > best_score:
            best_score = sc
            header_idx = idx
    return pd.read_csv(io.StringIO(text), header=header_idx)


def _map_columns(df: pd.DataFrame) -> Dict[str, str]:
    cleaned_to_orig = {_clean_header(c): c for c in df.columns}
    mapping: Dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in cleaned_to_orig:
                mapping[canonical] = cleaned_to_orig[alias]
                break
        if canonical not in mapping:
            for col_clean, orig in cleaned_to_orig.items():
                if any(alias in col_clean for alias in aliases):
                    mapping[canonical] = orig
                    break
    return mapping


def _extract_from_gstn_json(payload: Any) -> Tuple[List[Dict[str, Any]], Optional[str], Optional[Dict[str, float]]]:
    """Parse official GSTR-2B, GSTR-1, GSTR-3B, or tabular JSON payloads."""
    # 1. GSTR-3B Summary JSON
    if isinstance(payload, dict) and ("sup_details" in payload or "itc_elg" in payload):
        sup = payload.get("sup_details", {}).get("osup_det", {})
        itc_net = payload.get("itc_elg", {}).get("itc_net", {})
        gstr3b_totals = {
            "out_taxable_value": _to_float(sup.get("txval")),
            "out_igst": _to_float(sup.get("iamt")),
            "out_cgst": _to_float(sup.get("camt")),
            "out_sgst": _to_float(sup.get("samt")),
            "itc_igst": _to_float(itc_net.get("iamt")),
            "itc_cgst": _to_float(itc_net.get("camt")),
            "itc_sgst": _to_float(itc_net.get("samt")),
        }
        return [], "gstr3b", gstr3b_totals

    # 2. GSTR-2B JSON (data.docdata or docdata)
    docdata = None
    detected_hint = None
    if isinstance(payload, dict):
        if isinstance(payload.get("data"), dict) and "docdata" in payload["data"]:
            docdata = payload["data"]["docdata"]
            detected_hint = "gstr2b"
        elif "docdata" in payload:
            docdata = payload["docdata"]
            detected_hint = "gstr2b"

    rows: List[Dict[str, Any]] = []

    if isinstance(docdata, dict):
        for section in ("b2b", "b2ba"):
            for supplier in docdata.get(section, []) or []:
                ctin = _clean_str(supplier.get("ctin"))
                name = _clean_str(supplier.get("trdnm") or supplier.get("name") or ctin or "Unknown Supplier")
                for inv in supplier.get("inv", []) or []:
                    items = inv.get("items") or inv.get("itms") or []
                    if items:
                        txval = sum(_to_float((it.get("itm_det") or it).get("txval")) for it in items)
                        igst = sum(_to_float((it.get("itm_det") or it).get("igst") or (it.get("itm_det") or it).get("iamt")) for it in items)
                        cgst = sum(_to_float((it.get("itm_det") or it).get("cgst") or (it.get("itm_det") or it).get("camt")) for it in items)
                        sgst = sum(_to_float((it.get("itm_det") or it).get("sgst") or (it.get("itm_det") or it).get("samt")) for it in items)
                        cess = sum(_to_float((it.get("itm_det") or it).get("cess") or (it.get("itm_det") or it).get("csamt")) for it in items)
                    else:
                        txval = _to_float(inv.get("txval"))
                        igst = _to_float(inv.get("igst") or inv.get("iamt"))
                        cgst = _to_float(inv.get("cgst") or inv.get("camt"))
                        sgst = _to_float(inv.get("sgst") or inv.get("samt"))
                        cess = _to_float(inv.get("cess") or inv.get("csamt"))
                    rows.append({
                        "gstin": ctin,
                        "party_name": name,
                        "invoice_no": _clean_str(inv.get("inum")),
                        "invoice_date": _clean_str(inv.get("dt") or inv.get("idt")),
                        "invoice_value": _to_float(inv.get("val")),
                        "taxable_value": txval,
                        "igst": igst,
                        "cgst": cgst,
                        "sgst": sgst,
                        "cess": cess,
                        "itc_avail": _clean_str(inv.get("itcavl") or "Yes"),
                    })
        for section in ("cdnr", "cdnra"):
            for supplier in docdata.get(section, []) or []:
                ctin = _clean_str(supplier.get("ctin"))
                name = _clean_str(supplier.get("trdnm") or ctin or "Unknown Supplier")
                for nt in supplier.get("nt", []) or []:
                    sign = -1.0 if _clean_str(nt.get("typ")).upper() == "C" else 1.0
                    items = nt.get("items") or nt.get("itms") or []
                    txval = sign * sum(_to_float((it.get("itm_det") or it).get("txval")) for it in items) if items else sign * _to_float(nt.get("txval"))
                    igst = sign * sum(_to_float((it.get("itm_det") or it).get("igst") or (it.get("itm_det") or it).get("iamt")) for it in items) if items else sign * _to_float(nt.get("igst") or nt.get("iamt"))
                    cgst = sign * sum(_to_float((it.get("itm_det") or it).get("cgst") or (it.get("itm_det") or it).get("camt")) for it in items) if items else sign * _to_float(nt.get("cgst") or nt.get("camt"))
                    sgst = sign * sum(_to_float((it.get("itm_det") or it).get("sgst") or (it.get("itm_det") or it).get("samt")) for it in items) if items else sign * _to_float(nt.get("sgst") or nt.get("samt"))
                    cess = sign * sum(_to_float((it.get("itm_det") or it).get("cess") or (it.get("itm_det") or it).get("csamt")) for it in items) if items else sign * _to_float(nt.get("cess") or nt.get("csamt"))
                    rows.append({
                        "gstin": ctin,
                        "party_name": name,
                        "invoice_no": _clean_str(nt.get("ntnum")),
                        "invoice_date": _clean_str(nt.get("dt")),
                        "invoice_value": sign * _to_float(nt.get("val")),
                        "taxable_value": txval,
                        "igst": igst,
                        "cgst": cgst,
                        "sgst": sgst,
                        "cess": cess,
                        "itc_avail": _clean_str(nt.get("itcavl") or "Yes"),
                    })
        return rows, detected_hint, None

    # 3. GSTR-1 JSON (top-level b2b / cdnr / b2cs)
    if isinstance(payload, dict) and ("b2b" in payload or "b2cl" in payload or "cdnr" in payload):
        for customer in payload.get("b2b", []) or []:
            ctin = _clean_str(customer.get("ctin"))
            for inv in customer.get("inv", []) or []:
                itms = inv.get("itms") or []
                txval = sum(_to_float((it.get("itm_det") or it).get("txval")) for it in itms)
                igst = sum(_to_float((it.get("itm_det") or it).get("iamt") or (it.get("itm_det") or it).get("igst")) for it in itms)
                cgst = sum(_to_float((it.get("itm_det") or it).get("camt") or (it.get("itm_det") or it).get("cgst")) for it in itms)
                sgst = sum(_to_float((it.get("itm_det") or it).get("samt") or (it.get("itm_det") or it).get("sgst")) for it in itms)
                cess = sum(_to_float((it.get("itm_det") or it).get("csamt") or (it.get("itm_det") or it).get("cess")) for it in itms)
                rows.append({
                    "gstin": ctin,
                    "party_name": ctin or "B2B Customer",
                    "invoice_no": _clean_str(inv.get("inum")),
                    "invoice_date": _clean_str(inv.get("idt")),
                    "invoice_value": _to_float(inv.get("val")),
                    "taxable_value": txval,
                    "igst": igst,
                    "cgst": cgst,
                    "sgst": sgst,
                    "cess": cess,
                    "itc_avail": "Yes",
                })
        return rows, "gstr1", None

    # 4. Generic tabular JSON list or {"records": [...]} / {"data": [...]}
    records = None
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        for key in ("records", "invoices", "rows", "data"):
            if isinstance(payload.get(key), list):
                records = payload[key]
                break

    if records is not None:
        df = pd.DataFrame(records)
        return _dataframe_to_rows(df), None, None

    raise ValueError("Unrecognized JSON structure. Expected GSTR-2B, GSTR-1, GSTR-3B, or invoice array JSON.")


def _dataframe_to_rows(df: pd.DataFrame) -> List[Dict[str, Any]]:
    if df.empty:
        return []
    col_map = _map_columns(df)
    rows: List[Dict[str, Any]] = []

    for _, raw in df.iterrows():
        gstin = _clean_str(raw.get(col_map["gstin"])) if "gstin" in col_map else ""
        party_name = _clean_str(raw.get(col_map["party_name"])) if "party_name" in col_map else ""
        invoice_no = _clean_str(raw.get(col_map["invoice_no"])) if "invoice_no" in col_map else ""
        invoice_date = _clean_str(raw.get(col_map["invoice_date"])) if "invoice_date" in col_map else ""
        invoice_value = _to_float(raw.get(col_map["invoice_value"])) if "invoice_value" in col_map else 0.0
        taxable_value = _to_float(raw.get(col_map["taxable_value"])) if "taxable_value" in col_map else 0.0
        igst = _to_float(raw.get(col_map["igst"])) if "igst" in col_map else 0.0
        cgst = _to_float(raw.get(col_map["cgst"])) if "cgst" in col_map else 0.0
        sgst = _to_float(raw.get(col_map["sgst"])) if "sgst" in col_map else 0.0
        cess = _to_float(raw.get(col_map["cess"])) if "cess" in col_map else 0.0
        itc_avail = _clean_str(raw.get(col_map["itc_avail"])) if "itc_avail" in col_map else "Yes"

        # Skip blank or summary Total rows
        if not invoice_no and not gstin and invoice_value == 0.0 and taxable_value == 0.0:
            continue
        first_text = f"{gstin} {party_name} {invoice_no}".lower()
        if any(tok in first_text for tok in ("grand total", "total")) and not invoice_no:
            continue

        if not party_name:
            party_name = gstin if gstin else "Unspecified Party"

        rows.append({
            "gstin": gstin.upper(),
            "party_name": party_name,
            "invoice_no": invoice_no,
            "invoice_date": invoice_date,
            "invoice_value": round(invoice_value, 2),
            "taxable_value": round(taxable_value, 2),
            "igst": round(igst, 2),
            "cgst": round(cgst, 2),
            "sgst": round(sgst, 2),
            "cess": round(cess, 2),
            "itc_avail": itc_avail or "Yes",
        })
    return rows


def detect_document_type(filename: str, rows: List[Dict[str, Any]], raw_columns: List[str], requested_type: str = "auto") -> str:
    if requested_type and requested_type != "auto":
        return requested_type

    fname = filename.lower()
    cols_joined = " ".join(_clean_header(c) for c in raw_columns)

    if "3b" in fname:
        return "gstr3b"
    if "gstr1" in fname or "gstr-1" in fname or "gstr_1" in fname or "sales" in fname or "outward" in fname or "recipient" in cols_joined:
        return "gstr1"
    if "2b" in fname or "gstr2b" in fname or "gstr-2b" in fname or "itc availability" in cols_joined or "gstr-1/iff/5" in cols_joined:
        return "gstr2b"
    return "purchase"


def parse_gst_document(filename: str, content: bytes, requested_type: str = "auto") -> Dict[str, Any]:
    lower = filename.lower()
    raw_columns: List[str] = []

    if lower.endswith(".json"):
        payload = json.loads(content.decode("utf-8-sig"))
        rows, json_hint, gstr3b_totals = _extract_from_gstn_json(payload)
        doc_type = requested_type if requested_type != "auto" else (json_hint or detect_document_type(filename, rows, [], requested_type))
        if gstr3b_totals is not None:
            return {
                "filename": filename,
                "doc_type": "gstr3b",
                "rows": [],
                "gstr3b_totals": gstr3b_totals,
                "has_expected_cols": True,
                "missing_cols": [],
            }
        has_expected = len(rows) > 0
        missing_cols: List[str] = [] if has_expected else ["invoice records"]
    elif lower.endswith(".csv"):
        df = _read_csv_with_header_scan(content)
        raw_columns = [str(c) for c in df.columns]
        col_map = _map_columns(df)
        missing_cols = [c for c in ("gstin", "invoice_no", "invoice_value") if c not in col_map]
        has_expected = len(missing_cols) == 0
        rows = _dataframe_to_rows(df)
        doc_type = detect_document_type(filename, rows, raw_columns, requested_type)
    elif lower.endswith((".xlsx", ".xls")):
        df = _find_best_dataframe_from_excel(content)
        raw_columns = [str(c) for c in df.columns]
        col_map = _map_columns(df)
        missing_cols = [c for c in ("gstin", "invoice_no", "invoice_value") if c not in col_map]
        has_expected = len(missing_cols) == 0
        rows = _dataframe_to_rows(df)
        doc_type = detect_document_type(filename, rows, raw_columns, requested_type)
    else:
        raise ValueError("Unsupported file format. Please upload CSV, Excel (.xlsx/.xls), or GST Portal JSON (.json).")

    return {
        "filename": filename,
        "doc_type": doc_type,
        "rows": rows,
        "gstr3b_totals": None,
        "has_expected_cols": has_expected,
        "missing_cols": missing_cols,
    }


def _row_tax_total(row: Dict[str, Any]) -> float:
    return round(row["igst"] + row["cgst"] + row["sgst"] + row["cess"], 2)


def _is_itc_eligible(row: Dict[str, Any]) -> bool:
    return not row.get("itc_avail", "Yes").strip().lower().startswith("n")


def analyze_single_document(parsed: Dict[str, Any]) -> Dict[str, Any]:
    rows = parsed["rows"]
    doc_type = parsed["doc_type"]
    findings: List[Dict[str, Any]] = []

    if parsed["gstr3b_totals"] is not None:
        t = parsed["gstr3b_totals"]
        return {
            "status": "success",
            "doc_type": doc_type,
            "rows_processed": 1,
            "summary": {
                "doc_type": "GSTR-3B Summary JSON",
                "invoice_count": 0,
                "taxable_value": round(t["out_taxable_value"], 2),
                "igst": round(t["itc_igst"], 2),
                "cgst": round(t["itc_cgst"], 2),
                "sgst": round(t["itc_sgst"], 2),
                "total_tax": round(t["itc_igst"] + t["itc_cgst"] + t["itc_sgst"], 2),
                "eligible_itc": round(t["itc_igst"] + t["itc_cgst"] + t["itc_sgst"], 2),
                "out_taxable_value": round(t["out_taxable_value"], 2),
                "out_igst": round(t["out_igst"], 2),
                "out_cgst": round(t["out_cgst"], 2),
                "out_sgst": round(t["out_sgst"], 2),
                "issues_count": 0,
            },
            "findings": [],
        }

    if not parsed["has_expected_cols"] and not rows:
        findings.append({
            "invoice_no": "-",
            "party_name": parsed["filename"],
            "gstin": "",
            "portal_itc": 0.0,
            "books_itc": 0.0,
            "difference": 0.0,
            "type": "Data Format Warning",
            "severity": "warning",
            "description": f"Missing standard GST columns ({', '.join(parsed['missing_cols'])}). Verify the file headers.",
        })

    if len(rows) == 0:
        findings.append({
            "invoice_no": "-",
            "party_name": parsed["filename"],
            "gstin": "",
            "portal_itc": 0.0,
            "books_itc": 0.0,
            "difference": 0.0,
            "type": "Empty File",
            "severity": "warning",
            "description": "No invoice rows could be extracted from this document.",
        })

    seen_invoices = set()
    for r in rows:
        inv_no = r["invoice_no"] or "(No Invoice No)"
        party = r["party_name"]
        gstin = r["gstin"]
        tax = _row_tax_total(r)
        is_portal = doc_type == "gstr2b"
        p_itc = tax if is_portal else 0.0
        b_itc = 0.0 if is_portal else tax

        # 1. Missing or invalid GSTIN
        if not gstin:
            findings.append({
                "invoice_no": inv_no,
                "party_name": party,
                "gstin": "",
                "portal_itc": p_itc,
                "books_itc": b_itc,
                "difference": round(-tax if not is_portal else tax, 2),
                "type": "Missing GSTIN",
                "severity": "error",
                "description": f"Supplier GSTIN missing on invoice {inv_no}; ITC of ₹{tax:,.2f} is ineligible.",
            })
        elif not GSTIN_REGEX.match(gstin):
            findings.append({
                "invoice_no": inv_no,
                "party_name": party,
                "gstin": gstin,
                "portal_itc": p_itc,
                "books_itc": b_itc,
                "difference": 0.0,
                "type": "Invalid GSTIN Format",
                "severity": "error",
                "description": f"GSTIN '{gstin}' does not match standard 15-character GSTIN format.",
            })

        # 2. Arithmetic mismatch: Taxable + Taxes != Invoice Value
        if r["invoice_value"] != 0.0 and r["taxable_value"] != 0.0:
            computed_total = r["taxable_value"] + tax
            diff = round(r["invoice_value"] - computed_total, 2)
            if abs(diff) > 1.0:
                findings.append({
                    "invoice_no": inv_no,
                    "party_name": party,
                    "gstin": gstin,
                    "portal_itc": p_itc,
                    "books_itc": b_itc,
                    "difference": diff,
                    "type": "Arithmetic Mismatch",
                    "severity": "error",
                    "description": f"Taxable (₹{r['taxable_value']:,.2f}) + Tax (₹{tax:,.2f}) = ₹{computed_total:,.2f}, but Invoice Value is ₹{r['invoice_value']:,.2f} (Diff ₹{diff:,.2f}).",
                })

        # 3. Ineligible ITC flag (GSTR-2B)
        if doc_type == "gstr2b" and not _is_itc_eligible(r):
            findings.append({
                "invoice_no": inv_no,
                "party_name": party,
                "gstin": gstin,
                "portal_itc": 0.0,
                "books_itc": tax,
                "difference": round(-tax, 2),
                "type": "ITC Ineligible (2B)",
                "severity": "warning",
                "description": f"Marked 'ITC Availability = No' in GSTR-2B for {party} (Tax ₹{tax:,.2f}).",
            })

        # 4. Credit Note / Negative value
        if r["invoice_value"] < 0 or r["taxable_value"] < 0:
            findings.append({
                "invoice_no": inv_no,
                "party_name": party,
                "gstin": gstin,
                "portal_itc": p_itc,
                "books_itc": b_itc,
                "difference": round(tax, 2),
                "type": "Credit Note Identified",
                "severity": "warning",
                "description": f"Negative invoice value ₹{r['invoice_value']:,.2f} detected — verify ITC reversal / credit note adjustment.",
            })

        # 5. Duplicate invoice number
        inv_key = (gstin, inv_no.upper())
        if r["invoice_no"] and inv_key in seen_invoices:
            findings.append({
                "invoice_no": inv_no,
                "party_name": party,
                "gstin": gstin,
                "portal_itc": p_itc,
                "books_itc": b_itc,
                "difference": round(tax, 2),
                "type": "Duplicate Invoice",
                "severity": "warning",
                "description": f"Duplicate invoice '{inv_no}' found for {party}.",
            })
        seen_invoices.add(inv_key)

    total_taxable = round(sum(r["taxable_value"] for r in rows), 2)
    total_igst = round(sum(r["igst"] for r in rows), 2)
    total_cgst = round(sum(r["cgst"] for r in rows), 2)
    total_sgst = round(sum(r["sgst"] for r in rows), 2)
    total_cess = round(sum(r["cess"] for r in rows), 2)
    total_tax = round(total_igst + total_cgst + total_sgst + total_cess, 2)
    total_inv_val = round(sum(r["invoice_value"] for r in rows), 2)

    elig_rows = [r for r in rows if _is_itc_eligible(r) and r["gstin"]] if doc_type == "gstr2b" else rows
    elig_igst = round(sum(r["igst"] for r in elig_rows), 2)
    elig_cgst = round(sum(r["cgst"] for r in elig_rows), 2)
    elig_sgst = round(sum(r["sgst"] for r in elig_rows), 2)
    elig_itc = round(elig_igst + elig_cgst + elig_sgst, 2)

    has_errors = any(f["severity"] == "error" for f in findings)
    status = "error" if has_errors else ("warning" if findings else "success")

    doc_label_map = {
        "gstr2b": "Portal GSTR-2B",
        "gstr1": "Outward GSTR-1 / Sales",
        "purchase": "Purchase Register (Books)",
        "gstr3b": "GSTR-3B Summary",
    }

    return {
        "status": status,
        "doc_type": doc_type,
        "rows_processed": len(rows),
        "summary": {
            "doc_type": doc_label_map.get(doc_type, doc_type.upper()),
            "invoice_count": len(rows),
            "invoice_value": total_inv_val,
            "taxable_value": total_taxable,
            "igst": total_igst,
            "cgst": total_cgst,
            "sgst": total_sgst,
            "cess": total_cess,
            "total_tax": total_tax,
            "eligible_itc": elig_itc,
            "eligible_igst": elig_igst,
            "eligible_cgst": elig_cgst,
            "eligible_sgst": elig_sgst,
            "issues_count": len(findings),
        },
        "findings": findings,
    }


def _aggregate_by_invoice(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        key = r["invoice_no"].strip().upper()
        if not key:
            continue
        if key not in grouped:
            grouped[key] = {
                "invoice_no": r["invoice_no"].strip(),
                "party_name": r["party_name"],
                "gstin": r["gstin"],
                "taxable_value": r["taxable_value"],
                "igst": r["igst"],
                "cgst": r["cgst"],
                "sgst": r["sgst"],
                "cess": r["cess"],
                "itc_total": _row_tax_total(r),
                "itc_eligible": _is_itc_eligible(r),
            }
        else:
            g = grouped[key]
            g["taxable_value"] = round(g["taxable_value"] + r["taxable_value"], 2)
            g["igst"] = round(g["igst"] + r["igst"], 2)
            g["cgst"] = round(g["cgst"] + r["cgst"], 2)
            g["sgst"] = round(g["sgst"] + r["sgst"], 2)
            g["cess"] = round(g["cess"] + r["cess"], 2)
            g["itc_total"] = round(g["itc_total"] + _row_tax_total(r), 2)
    return grouped


def reconcile_two_documents(parsed_a: Dict[str, Any], parsed_b: Dict[str, Any]) -> Dict[str, Any]:
    # Identify which file is Portal GSTR-2B and which is Books Purchase Register
    if parsed_b["doc_type"] == "gstr2b" and parsed_a["doc_type"] != "gstr2b":
        portal_doc, books_doc = parsed_b, parsed_a
    else:
        portal_doc, books_doc = parsed_a, parsed_b

    portal_map = _aggregate_by_invoice(portal_doc["rows"])
    books_map = _aggregate_by_invoice(books_doc["rows"])

    all_keys = sorted(set(portal_map.keys()) | set(books_map.keys()))
    findings: List[Dict[str, Any]] = []
    matched_count = 0

    for key in all_keys:
        p = portal_map.get(key)
        b = books_map.get(key)

        if p and not b:
            findings.append({
                "invoice_no": p["invoice_no"],
                "party_name": p["party_name"],
                "gstin": p["gstin"],
                "portal_itc": p["itc_total"],
                "books_itc": 0.0,
                "difference": round(p["itc_total"], 2),
                "type": "Missing in Purchase Register",
                "severity": "warning",
                "description": f"Invoice present in {portal_doc['filename']} (₹{p['itc_total']:,.2f} ITC) but missing from {books_doc['filename']}.",
            })
        elif b and not p:
            findings.append({
                "invoice_no": b["invoice_no"],
                "party_name": b["party_name"],
                "gstin": b["gstin"],
                "portal_itc": 0.0,
                "books_itc": b["itc_total"],
                "difference": round(-b["itc_total"], 2),
                "type": "Missing in GSTR-2B",
                "severity": "error",
                "description": f"Invoice booked in {books_doc['filename']} (₹{b['itc_total']:,.2f} ITC) but supplier has not filed it in {portal_doc['filename']}.",
            })
        elif p and b:
            tax_diff = round(p["itc_total"] - b["itc_total"], 2)
            val_diff = round(p["taxable_value"] - b["taxable_value"], 2)
            if abs(tax_diff) > 1.0:
                findings.append({
                    "invoice_no": p["invoice_no"],
                    "party_name": p["party_name"] or b["party_name"],
                    "gstin": p["gstin"] or b["gstin"],
                    "portal_itc": p["itc_total"],
                    "books_itc": b["itc_total"],
                    "difference": tax_diff,
                    "type": "ITC Mismatch (2B vs Books)",
                    "severity": "error",
                    "description": f"Portal ITC ₹{p['itc_total']:,.2f} vs Books ITC ₹{b['itc_total']:,.2f} (Diff ₹{tax_diff:,.2f}).",
                })
            elif abs(val_diff) > 1.0:
                findings.append({
                    "invoice_no": p["invoice_no"],
                    "party_name": p["party_name"] or b["party_name"],
                    "gstin": p["gstin"] or b["gstin"],
                    "portal_itc": p["itc_total"],
                    "books_itc": b["itc_total"],
                    "difference": val_diff,
                    "type": "Taxable Value Diff",
                    "severity": "warning",
                    "description": f"Taxable value differs: Portal ₹{p['taxable_value']:,.2f} vs Books ₹{b['taxable_value']:,.2f}.",
                })
            else:
                matched_count += 1

    portal_igst = round(sum(r["igst"] for r in portal_doc["rows"] if _is_itc_eligible(r)), 2)
    portal_cgst = round(sum(r["cgst"] for r in portal_doc["rows"] if _is_itc_eligible(r)), 2)
    portal_sgst = round(sum(r["sgst"] for r in portal_doc["rows"] if _is_itc_eligible(r)), 2)
    portal_total_itc = round(portal_igst + portal_cgst + portal_sgst, 2)
    books_total_itc = round(sum(_row_tax_total(r) for r in books_doc["rows"]), 2)

    has_errors = any(f["severity"] == "error" for f in findings)
    status = "error" if has_errors else ("warning" if findings else "success")

    return {
        "status": status,
        "portal_filename": portal_doc["filename"],
        "books_filename": books_doc["filename"],
        "rows_processed": len(portal_doc["rows"]) + len(books_doc["rows"]),
        "summary": {
            "doc_type": "GSTR-2B vs Purchase Register",
            "portal_file": portal_doc["filename"],
            "books_file": books_doc["filename"],
            "portal_invoices": len(portal_map),
            "books_invoices": len(books_map),
            "matched_count": matched_count,
            "issues_count": len(findings),
            "portal_itc": portal_total_itc,
            "books_itc": books_total_itc,
            "net_itc_diff": round(portal_total_itc - books_total_itc, 2),
            "eligible_igst": portal_igst,
            "eligible_cgst": portal_cgst,
            "eligible_sgst": portal_sgst,
            "taxable_value": round(sum(r["taxable_value"] for r in portal_doc["rows"]), 2),
        },
        "findings": findings,
    }
