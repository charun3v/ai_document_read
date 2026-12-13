"""Structured LIS/RIS HL7 v2 ORU message ingestion adapter."""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any

from django.db import transaction
from django.utils import timezone
from schemas.canonical import ExtractionMethod, ObservationDataType, PresenceState

from apps.application_registry.models import RegisteredApplication
from apps.audit.services import record_audit_event
from apps.classification.models import ClassificationStatus, DocumentSegment
from apps.classification.taxonomy import ensure_default_document_types
from apps.documents.models import IngestStatus, PatientIdentityStatus, SourceDocument
from apps.extraction.models import (
    ExtractedObservation,
    ExtractionRun,
    ExtractionSchemaVersion,
    ModelRegistry,
    SchemaLifecycleState,
)
from apps.patients.models import MasterPatientReference, normalize_uhid


def ingest_hl7_oru_message(
    *,
    application: RegisteredApplication,
    raw_hl7: str,
    source_message_id: str,
    actor_id: str,
) -> dict[str, Any]:
    """Parse HL7 v2 ORU segments (PID/OBR/OBX) deterministically into canonical observations."""
    lines = [ln.strip() for ln in raw_hl7.strip().splitlines() if ln.strip()]
    uhid = ""
    obs_date = None
    obx_rows: list[dict[str, Any]] = []

    for line in lines:
        fields = line.split("|")
        seg_type = fields[0].upper()
        if seg_type == "PID" and len(fields) > 3:
            uhid = fields[3].split("^")[0].strip()
        elif seg_type == "OBR" and len(fields) > 7 and fields[7]:
            raw_dt = fields[7][:8]
            try:
                obs_date = datetime.strptime(raw_dt, "%Y%m%d").date()
            except ValueError:
                obs_date = None
        elif seg_type == "OBX" and len(fields) >= 6:
            code_parts = fields[3].split("^")
            loinc = code_parts[0].strip()
            name = code_parts[1].strip() if len(code_parts) > 1 else loinc
            val_raw = fields[5].strip()
            unit = fields[6].split("^")[0].strip() if len(fields) > 6 else ""
            ref_range = fields[7].strip() if len(fields) > 7 else ""
            abn = fields[8].strip() if len(fields) > 8 else ""
            obx_rows.append(
                {
                    "loinc": loinc,
                    "name": name,
                    "val_raw": val_raw,
                    "unit": unit,
                    "ref_range": ref_range,
                    "abn": abn,
                }
            )

    if not uhid:
        raise ValueError("HL7 ORU message missing PID-3 UHID.")

    taxonomy = ensure_default_document_types()
    doc_type = taxonomy["LAB_CBC"]
    schema_ver, _ = ExtractionSchemaVersion.objects.get_or_create(
        schema_code="lab.hl7_oru.v1",
        version="1.0.0",
        defaults={"document_type": doc_type, "lifecycle_state": SchemaLifecycleState.ACTIVE},
    )
    model_reg, _ = ModelRegistry.objects.get_or_create(
        model_identifier="hl7-oru-parser-v1",
        defaults={"provider": "DETERMINISTIC", "is_active": True},
    )

    with transaction.atomic():
        patient, _ = MasterPatientReference.objects.get_or_create(
            normalized_uhid=normalize_uhid(uhid),
            defaults={"display_uhid": uhid},
        )
        doc = SourceDocument.objects.create(
            application=application,
            master_patient=patient,
            source_doc_id=source_message_id,
            sha256_hash=hashlib.sha256(raw_hl7.encode("utf-8")).hexdigest(),
            original_filename=f"{source_message_id}.hl7",
            auto_display_title="Structured LIS Laboratory Report",
            mime_type="application/hl7-v2",
            page_count=1,
            ingest_status=IngestStatus.REGISTERED,
            identity_status=PatientIdentityStatus.MATCHED,
            uploader_id=actor_id,
            uploader_role="SERVICE",
            upload_timestamp=timezone.now(),
        )
        seg = DocumentSegment.objects.create(
            document=doc,
            document_type=doc_type,
            report_date=obs_date,
            classification_status=ClassificationStatus.AUTO_CLASSIFIED,
            classification_method="HL7_ORU_V2",
        )
        run = ExtractionRun.objects.create(
            segment=seg,
            schema_version=schema_ver,
            model_registry=model_reg,
            status="COMPLETED",
            structured_payload={"obx_count": len(obx_rows)},
        )
        for idx, row in enumerate(obx_rows):
            try:
                num_val: Any = float(row["val_raw"])
                dtype = ObservationDataType.DECIMAL.value
            except ValueError:
                num_val = row["val_raw"]
                dtype = ObservationDataType.TEXT.value

            ExtractedObservation.objects.create(
                extraction_run=run,
                document=doc,
                segment=seg,
                master_patient=patient,
                concept_code=f"LOINC:{row['loinc']}",
                terminology_system="LOINC",
                field_path=f"obx[{idx}].{row['name']}",
                presence_state=PresenceState.PRESENT.value,
                raw_value=row["val_raw"],
                normalized_value=num_val,
                data_type=dtype,
                raw_unit=row["unit"],
                normalized_unit=row["unit"],
                observation_date=obs_date,
                reported_abnormality_flag=row["abn"],
                extraction_method=ExtractionMethod.DETERMINISTIC_TEXT.value,
            )

    record_audit_event(
        action="HL7_ORU_INGESTED",
        target_type="SourceDocument",
        target_id=doc.id,
        actor_type="SERVICE",
        actor_id=actor_id,
        application_code=application.app_code,
        metadata={"obx_count": len(obx_rows)},
    )
    return {"document_id": str(doc.id), "observations_created": len(obx_rows)}
