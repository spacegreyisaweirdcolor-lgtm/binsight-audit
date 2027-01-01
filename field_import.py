"""Safe field import workflow. Explicit confirmation required before replacing an audit."""
from datetime import date
import io
from optimize_engine import clean, opportunities
from optimize_ui import import_audit_csv

MAX_FILE_BYTES=5_000_000
MAX_ROWS=20000


def preview_field_import(data, existing, replace=False):
    """Validate and return new rows and verified sample stats; does not mutate existing data."""
    if not isinstance(data,bytes) or not data or len(data)>MAX_FILE_BYTES:
        raise ValueError("Upload a nonempty CSV of at most 5 MB.")
    incoming=import_audit_csv(io.BytesIO(data))
    for row in incoming:
        if row.get("data_source")=="demo":
            raise ValueError("Synthetic/demo rows are not permitted in the measured field import.")
        for name in ("record_id","site","date","location","item_name","material_category"):
            if not clean(row.get(name)):
                raise ValueError(f"Every measured field row requires a nonempty {name}. Add stable unique record IDs before importing.")
        try:
            if date.fromisoformat(clean(row["date"])).isoformat()!=clean(row["date"]):
                raise ValueError("noncanonical date")
        except ValueError:
            raise ValueError("Audit dates must use YYYY-MM-DD.") from None
    existing=list(existing)
    if not replace and any(r.get("data_source")=="demo" for r in existing):
        raise ValueError("The current log includes synthetic data. Explicitly replace the log before importing field records.")
    combined=incoming if replace else existing+incoming
    if len(combined)>MAX_ROWS:
        raise ValueError("Combined audit log exceeds 20,000 records. Save and replace with the relevant sample.")
    ids=[clean(r.get("record_id")) for r in combined]
    ids=[i for i in ids if i]
    if len(ids)!=len(set(ids)):
        raise ValueError("Duplicate record ID within or across audit files. No rows were changed.")
    # Independent verification rules remain exclusively in the existing engine.
    _,stats=opportunities(incoming)
    return combined, stats, len(incoming)
