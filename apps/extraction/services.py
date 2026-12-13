"""Phase 2 & Phase 5 orchestration: identity, multi-doc segmentation, extraction, and evidence."""

from __future__ import annotations

import time
from typing import Any

from ai_engine.evidence.bbox_aligner import AlignedEvidence, align_quote_to_pages
from ai_engine.extractors.clinical_llm_extractor import (
    extract_ct_report_with_llm,
    extract_histopathology_with_llm,
)
from ai_engine.extractors.lab_table_parser import parse_lab_report
from ai_engine.llm.client import InferenceUnavailableError, LLMClient, OllamaClient
from ai_engine.segmentation.page_segmenter import segment_document_pages
from ai_engine.validation.duplicate_detector import (
    build_auto_display_title,
    detect_amendment_cues,
)
from ai_engine.validation.patient_identity import verify_patient_identity
from django.conf import settings
from django.db import transaction
from schemas.canonical import (
    Criticality,
    EvidenceQuality,
    ExtractionMethod,
    ObservationDataType,
    PathologyReviewType,
    PresenceState,
    ValidationStatus,
)
from schemas.imaging.ct_report import CTReportSchemaV1
from schemas.laboratory.cbc import CBCSchemaV1
from schemas.laboratory.renal_biochem import RenalBiochemSchemaV1
from schemas.pathology.histopathology import HistopathologySchemaV1

from apps.audit.services import record_audit_event
from apps.classification.models import ClassificationStatus, DocumentSegment
from apps.classification.taxonomy import ensure_default_document_types
from apps.documents.models import (
    DocumentPage,
    DocumentRelationship,
    DocumentType,
    RelationshipType,
    SourceDocument,
)
from apps.documents.storage import read_artifact_bytes
from apps.evidence.models import FieldEvidence, PatientIdentityCheck
from apps.extraction.models import (
    ExtractedObservation,
    ExtractionRun,
    ExtractionSchemaVersion,
    ModelRegistry,
    SchemaLifecycleState,
)

SCHEMA_MAP: dict[str, tuple[str, dict[str, Any]]] = {
    "LAB_CBC": ("lab.cbc.v1", CBCSchemaV1.model_json_schema()),
    "LAB_RENAL_BIOCHEM": ("lab.renal_biochem.v1", RenalBiochemSchemaV1.model_json_schema()),
    "PATH_HISTOPATHOLOGY": (
        "pathology.histopathology.v1",
        HistopathologySchemaV1.model_json_schema(),
    ),
    "IMG_CT_REPORT": ("imaging.ct_report.v1", CTReportSchemaV1.model_json_schema()),
}


def _get_or_create_schema(doc_type: DocumentType) -> ExtractionSchemaVersion | None:
    if doc_type.code not in SCHEMA_MAP:
        return None
    schema_code, json_schema = SCHEMA_MAP[doc_type.code]
    schema_ver, _ = ExtractionSchemaVersion.objects.get_or_create(
        schema_code=schema_code,
        version="1.0.0",
        defaults={
            "document_type": doc_type,
            "lifecycle_state": SchemaLifecycleState.ACTIVE,
            "json_schema": json_schema,
        },
    )
    return schema_ver


def _save_observation_with_evidence(
    *,
    run: ExtractionRun,
    doc: SourceDocument,
    segment: DocumentSegment,
    concept_code: str,
    terminology_system: str,
    field_path: str,
    presence_state: str,
    raw_value: Any,
    normalized_value: Any,
    data_type: str,
    extraction_method: str,
    criticality: str,
    pages_data: list[tuple[int, str, list[dict[str, Any]]]],
    search_terms: list[str],
    entity_group: dict[str, Any] | None = None,
    raw_unit: str = "",
    normalized_unit: str = "",
    observation_date: Any = None,
    ref_low: float | None = None,
    ref_high: float | None = None,
    abnormality_flag: str = "",
    validation_flags: list[str] | None = None,
) -> ExtractedObservation:
    flags = list(validation_flags or [])
    val_status = ValidationStatus.SUSPICIOUS.value if flags else ValidationStatus.VALID.value

    aligned: AlignedEvidence | None = None
    if presence_state != PresenceState.NOT_REPORTED.value and search_terms:
        aligned = align_quote_to_pages(search_terms=search_terms, pages_data=pages_data)
        if aligned is None and normalized_value is not None:
            val_status = ValidationStatus.UNSUPPORTED.value
            if "MISSING_EVIDENCE" not in flags:
                flags.append("MISSING_EVIDENCE")

    obs = ExtractedObservation.objects.create(
        extraction_run=run,
        document=doc,
        segment=segment,
        master_patient=doc.master_patient,
        concept_code=concept_code,
        terminology_system=terminology_system,
        field_path=field_path,
        entity_group=entity_group,
        presence_state=presence_state,
        raw_value=raw_value,
        normalized_value=normalized_value,
        data_type=data_type,
        raw_unit=raw_unit,
        normalized_unit=normalized_unit,
        observation_date=observation_date,
        reported_reference_range_low=ref_low,
        reported_reference_range_high=ref_high,
        reported_abnormality_flag=abnormality_flag,
        extraction_method=extraction_method,
        criticality=criticality,
        validation_status=val_status,
        validation_flags=flags,
    )
    if aligned is not None:
        FieldEvidence.objects.create(
            observation=obs,
            page_number=aligned.page_number,
            exact_quote=aligned.exact_quote,
            bbox=aligned.bbox,
            evidence_quality=aligned.evidence_quality.value,
        )
    elif presence_state != PresenceState.NOT_REPORTED.value and normalized_value is not None:
        FieldEvidence.objects.create(
            observation=obs,
            page_number=segment.start_page,
            exact_quote=str(raw_value or normalized_value),
            bbox=None,
            evidence_quality=EvidenceQuality.UNSUPPORTED.value,
        )
    return obs


def extract_segment(
    segment: DocumentSegment,
    *,
    llm_client: LLMClient | None = None,
) -> ExtractionRun | None:
    """Run schema-guided extraction for a single DocumentSegment (page-scoped)."""
    t0 = time.monotonic()
    doc = segment.document
    schema_ver = _get_or_create_schema(segment.document_type)
    if schema_ver is None:
        return None

    seg_pages = list(
        DocumentPage.objects.filter(
            document=doc,
            page_number__gte=segment.start_page,
            page_number__lte=segment.end_page,
        ).order_by("page_number")
    )
    pages_data: list[tuple[int, str, list[dict[str, Any]]]] = [
        (p.page_number, p.extracted_text, p.word_boxes or []) for p in seg_pages
    ]
    seg_text = "\n".join(p.extracted_text for p in seg_pages)
    page_texts = [(p.page_number, p.extracted_text) for p in seg_pages]

    # Clear prior observations for this segment on re-extraction (e.g., after split/reclassify)
    ExtractedObservation.objects.filter(segment=segment).delete()

    if segment.document_type.code in {"LAB_CBC", "LAB_RENAL_BIOCHEM"}:
        model_reg, _ = ModelRegistry.objects.get_or_create(
            model_identifier="deterministic-table-parser-v1",
            defaults={"provider": "DETERMINISTIC", "is_active": True},
        )
        pdf_bytes = (
            read_artifact_bytes(doc.artifact_rel_path)
            if doc.mime_type == "application/pdf" and doc.artifact_rel_path
            else None
        )
        lab_model, parsed_rows = parse_lab_report(
            doc_type_code=segment.document_type.code,
            page_texts=page_texts,
            pdf_bytes=pdf_bytes,
        )
        # Keep only rows belonging to this segment's page range
        scoped_rows = [
            r for r in parsed_rows if segment.start_page <= r.page_number <= segment.end_page
        ]
        run = ExtractionRun.objects.create(
            segment=segment,
            schema_version=schema_ver,
            model_registry=model_reg,
            status="COMPLETED",
            raw_output_valid=True,
            structured_payload=lab_model.model_dump(mode="json"),
            duration_ms=int((time.monotonic() - t0) * 1000),
        )
        for idx, row in enumerate(scoped_rows):
            item = row.item
            concept = (
                f"LOINC:{item.loinc_code}" if item.loinc_code else item.standardized_name
            )
            _save_observation_with_evidence(
                run=run,
                doc=doc,
                segment=segment,
                concept_code=concept,
                terminology_system="LOINC" if item.loinc_code else "INTERNAL_ONCO",
                field_path=f"observations[{idx}].{item.standardized_name}",
                presence_state=item.presence_state.value,
                raw_value=item.numeric_value,
                normalized_value=item.standardized_value,
                data_type=ObservationDataType.DECIMAL.value,
                extraction_method=ExtractionMethod.DETERMINISTIC_TABLE.value,
                criticality=Criticality.ROUTINE.value,
                pages_data=pages_data,
                search_terms=[row.raw_line, f"{item.reported_name} {item.numeric_value}"],
                raw_unit=item.original_unit or "",
                normalized_unit=item.standardized_unit or "",
                observation_date=lab_model.result_date,
                ref_low=item.reference_low,
                ref_high=item.reference_high,
                abnormality_flag=item.abnormality_flag or "",
                validation_flags=item.suspicious_flags,
            )
        record_audit_event(
            action="EXTRACTION_COMPLETED",
            target_type="SourceDocument",
            target_id=doc.id,
            actor_type="SYSTEM",
            application_code=doc.application.app_code,
            metadata={
                "segment_id": str(segment.id),
                "schema": schema_ver.schema_code,
                "observations": len(scoped_rows),
            },
        )
        return run

    active_llm = llm_client or OllamaClient()
    model_id = settings.AICDIS_DEFAULT_TEXT_MODEL
    model_reg, _ = ModelRegistry.objects.get_or_create(
        model_identifier=model_id,
        defaults={
            "provider": "OLLAMA",
            "endpoint_url": settings.OLLAMA_BASE_URL,
            "is_active": True,
        },
    )
    try:
        if segment.document_type.code == "PATH_HISTOPATHOLOGY":
            path_model, _ = extract_histopathology_with_llm(
                llm_client=active_llm, model_identifier=model_id, document_text=seg_text
            )
            run = ExtractionRun.objects.create(
                segment=segment,
                schema_version=schema_ver,
                model_registry=model_reg,
                status="COMPLETED",
                raw_output_valid=True,
                structured_payload=path_model.model_dump(mode="json"),
                duration_ms=int((time.monotonic() - t0) * 1000),
            )
            _persist_histopathology_observations(run, doc, segment, path_model, pages_data)
        else:
            ct_model, _ = extract_ct_report_with_llm(
                llm_client=active_llm, model_identifier=model_id, document_text=seg_text
            )
            run = ExtractionRun.objects.create(
                segment=segment,
                schema_version=schema_ver,
                model_registry=model_reg,
                status="COMPLETED",
                raw_output_valid=True,
                structured_payload=ct_model.model_dump(mode="json"),
                duration_ms=int((time.monotonic() - t0) * 1000),
            )
            _persist_ct_observations(run, doc, segment, ct_model, pages_data)

        record_audit_event(
            action="EXTRACTION_COMPLETED",
            target_type="SourceDocument",
            target_id=doc.id,
            actor_type="SYSTEM",
            application_code=doc.application.app_code,
            metadata={
                "segment_id": str(segment.id),
                "schema": schema_ver.schema_code,
                "model": model_id,
            },
        )
        return run
    except InferenceUnavailableError as exc:
        return ExtractionRun.objects.create(
            segment=segment,
            schema_version=schema_ver,
            model_registry=model_reg,
            status="INFERENCE_UNAVAILABLE",
            raw_output_valid=False,
            duration_ms=int((time.monotonic() - t0) * 1000),
            error_message=str(exc),
        )
    except Exception as exc:
        return ExtractionRun.objects.create(
            segment=segment,
            schema_version=schema_ver,
            model_registry=model_reg,
            status="FAILED",
            raw_output_valid=False,
            duration_ms=int((time.monotonic() - t0) * 1000),
            error_message=str(exc)[:500],
        )


def run_phase2_extraction(
    doc: SourceDocument, *, llm_client: LLMClient | None = None
) -> ExtractionRun | None:
    """Run identity check, multi-doc segmentation, amendment linking, and extraction."""
    taxonomy = ensure_default_document_types()
    pages = list(DocumentPage.objects.filter(document=doc).order_by("page_number"))
    full_text = "\n".join(p.extracted_text for p in pages)

    # 1. Patient identity check
    id_outcome = verify_patient_identity(
        document_text=full_text,
        expected_uhid=doc.master_patient.display_uhid,
        patient_context=doc.patient_context,
    )
    with transaction.atomic():
        PatientIdentityCheck.objects.update_or_create(
            document=doc,
            defaults={
                "extracted_uhid": id_outcome.extracted_uhid,
                "extracted_name": id_outcome.extracted_name,
                "extracted_age_years": id_outcome.extracted_age_years,
                "extracted_sex": id_outcome.extracted_sex,
                "extracted_accession": id_outcome.extracted_accession,
                "identity_status": id_outcome.identity_status,
                "match_details": id_outcome.match_details,
            },
        )
        doc.identity_status = id_outcome.identity_status
        doc.save(update_fields=["identity_status", "updated_at"])

    record_audit_event(
        action="PATIENT_IDENTITY_CHECKED",
        target_type="SourceDocument",
        target_id=doc.id,
        actor_type="SYSTEM",
        application_code=doc.application.app_code,
        metadata={"identity_status": id_outcome.identity_status},
    )

    # 2. Smart rescan duplicate & amended report detection
    amend_hint = detect_amendment_cues(full_text)
    if doc.normalized_text_hash and not amend_hint.is_amended_or_addendum:
        rescan_orig = (
            SourceDocument.objects.filter(
                master_patient=doc.master_patient,
                normalized_text_hash=doc.normalized_text_hash,
            )
            .exclude(id=doc.id)
            .order_by("created_at")
            .first()
        )
        if rescan_orig is not None:
            DocumentRelationship.objects.get_or_create(
                from_document=doc,
                to_document=rescan_orig,
                relationship_type=RelationshipType.RESCANNED_DUPLICATE,
            )

    # 3. Multi-document page segmentation
    spans = segment_document_pages([(p.page_number, p.extracted_text, p.is_blank) for p in pages])
    with transaction.atomic():
        DocumentSegment.objects.filter(document=doc).delete()
        segments: list[DocumentSegment] = []
        for span in spans:
            doc_type = taxonomy.get(span.doc_type_code, taxonomy["UNCLASSIFIED"])
            clf_status = (
                ClassificationStatus.UNCLASSIFIED
                if doc_type.code == "UNCLASSIFIED"
                else ClassificationStatus.AUTO_CLASSIFIED
            )
            review_type = (
                PathologyReviewType.AMENDED.value
                if amend_hint.is_amended_or_addendum
                else PathologyReviewType.PRIMARY.value
            )
            seg = DocumentSegment.objects.create(
                document=doc,
                start_page=span.start_page,
                end_page=span.end_page,
                document_type=doc_type,
                is_external_institution=doc.is_external_institution,
                pathology_review_type=review_type,
                accession_number=id_outcome.extracted_accession,
                classification_status=clf_status,
                classification_method=span.classification_method,
            )
            segments.append(seg)

        # Auto-link amended/addendum report to earlier report of same type
        if amend_hint.is_amended_or_addendum and segments:
            prior_seg = (
                DocumentSegment.objects.filter(
                    document__master_patient=doc.master_patient,
                    document_type=segments[0].document_type,
                )
                .exclude(document=doc)
                .order_by("-created_at")
                .first()
            )
            if prior_seg is not None:
                rel_type = (
                    RelationshipType.ADDENDUM_TO
                    if amend_hint.is_addendum
                    else RelationshipType.AMENDS
                )
                DocumentRelationship.objects.get_or_create(
                    from_document=doc,
                    to_document=prior_seg.document,
                    relationship_type=rel_type,
                )
                segments[0].parent_segment = prior_seg
                segments[0].save(update_fields=["parent_segment"])

        # Auto-naming without requiring uploader input
        if segments:
            title_base = (
                "Combined Clinical Record"
                if len(segments) > 1
                else segments[0].document_type.name
            )
            doc.auto_display_title = build_auto_display_title(
                doc_type_name=title_base,
                is_external=doc.is_external_institution,
                is_amended=amend_hint.is_amended_or_addendum,
            )
            doc.save(update_fields=["auto_display_title", "updated_at"])

    record_audit_event(
        action="SEGMENT_CLASSIFIED",
        target_type="SourceDocument",
        target_id=doc.id,
        actor_type="SYSTEM",
        application_code=doc.application.app_code,
        metadata={
            "segments": [
                {"pages": f"{s.start_page}-{s.end_page}", "type": s.document_type.code}
                for s in segments
            ]
        },
    )

    last_run: ExtractionRun | None = None
    for seg in segments:
        run = extract_segment(seg, llm_client=llm_client)
        if run is not None:
            last_run = run
    return last_run


def _persist_histopathology_observations(
    run: ExtractionRun,
    doc: SourceDocument,
    segment: DocumentSegment,
    model: HistopathologySchemaV1,
    pages_data: list[tuple[int, str, list[dict[str, Any]]]],
) -> None:
    if model.final_diagnosis_text:
        _save_observation_with_evidence(
            run=run,
            doc=doc,
            segment=segment,
            concept_code="ONCO.PATH.FINAL_DIAGNOSIS",
            terminology_system="INTERNAL_ONCO",
            field_path="final_diagnosis_text",
            presence_state=PresenceState.PRESENT.value,
            raw_value=model.final_diagnosis_text,
            normalized_value=model.final_diagnosis_text,
            data_type=ObservationDataType.TEXT.value,
            extraction_method=ExtractionMethod.LLM_STRUCTURED.value,
            criticality=Criticality.CRITICAL.value,
            pages_data=pages_data,
            search_terms=[model.final_diagnosis_text],
            observation_date=model.report_date,
        )
    for idx, spec in enumerate(model.specimens):
        group = {"type": "specimen", "index": idx, "label": spec.specimen_label}
        scalar_fields: list[tuple[str, str, Any, str, str]] = [
            (
                "ONCO.PATH.PRIMARY_SITE",
                "primary_site",
                spec.primary_site,
                ObservationDataType.TEXT.value,
                Criticality.CRITICAL.value,
            ),
            (
                "ONCO.PATH.LATERALITY",
                "laterality",
                spec.laterality.value,
                ObservationDataType.CATEGORICAL.value,
                Criticality.CRITICAL.value,
            ),
            (
                "ONCO.PATH.HISTOLOGY",
                "histological_diagnosis",
                spec.histological_diagnosis,
                ObservationDataType.TEXT.value,
                Criticality.CRITICAL.value,
            ),
            (
                "ONCO.PATH.GRADE",
                "histological_grade",
                spec.histological_grade,
                ObservationDataType.TEXT.value,
                Criticality.IMPORTANT.value,
            ),
            (
                "ONCO.PATH.MARGINS",
                "margin_status",
                spec.margin_status,
                ObservationDataType.TEXT.value,
                Criticality.CRITICAL.value,
            ),
            (
                "ONCO.PATH.REPORTED_PTNM",
                "reported_ptnm",
                spec.reported_ptnm,
                ObservationDataType.TEXT.value,
                Criticality.CRITICAL.value,
            ),
        ]
        for concept, fname, val, dtype, crit in scalar_fields:
            if val is None or val == PresenceState.NOT_REPORTED.value:
                _save_observation_with_evidence(
                    run=run,
                    doc=doc,
                    segment=segment,
                    concept_code=concept,
                    terminology_system="INTERNAL_ONCO",
                    field_path=f"specimens[{idx}].{fname}",
                    presence_state=PresenceState.NOT_REPORTED.value,
                    raw_value=None,
                    normalized_value=None,
                    data_type=dtype,
                    extraction_method=ExtractionMethod.LLM_STRUCTURED.value,
                    criticality=crit,
                    pages_data=pages_data,
                    search_terms=[],
                    entity_group=group,
                )
            else:
                _save_observation_with_evidence(
                    run=run,
                    doc=doc,
                    segment=segment,
                    concept_code=concept,
                    terminology_system="INTERNAL_ONCO",
                    field_path=f"specimens[{idx}].{fname}",
                    presence_state=PresenceState.PRESENT.value,
                    raw_value=val,
                    normalized_value=val,
                    data_type=dtype,
                    extraction_method=ExtractionMethod.LLM_STRUCTURED.value,
                    criticality=crit,
                    pages_data=pages_data,
                    search_terms=[str(val)],
                    entity_group=group,
                    observation_date=model.report_date,
                )

        for concept, fname, state in [
            ("ONCO.PATH.LVI", "lymphovascular_invasion", spec.lymphovascular_invasion),
            ("ONCO.PATH.PNI", "perineural_invasion", spec.perineural_invasion),
            ("ONCO.PATH.ENE", "extranodal_extension", spec.extranodal_extension),
        ]:
            norm = (
                None
                if state in {PresenceState.NOT_REPORTED, PresenceState.NOT_APPLICABLE}
                else state.value
            )
            terms = [fname.replace("_", " ")] if norm is not None else []
            _save_observation_with_evidence(
                run=run,
                doc=doc,
                segment=segment,
                concept_code=concept,
                terminology_system="INTERNAL_ONCO",
                field_path=f"specimens[{idx}].{fname}",
                presence_state=state.value,
                raw_value=norm,
                normalized_value=norm,
                data_type=ObservationDataType.CATEGORICAL.value,
                extraction_method=ExtractionMethod.LLM_STRUCTURED.value,
                criticality=Criticality.CRITICAL.value,
                pages_data=pages_data,
                search_terms=terms,
                entity_group=group,
                observation_date=model.report_date,
            )


def _persist_ct_observations(
    run: ExtractionRun,
    doc: SourceDocument,
    segment: DocumentSegment,
    model: CTReportSchemaV1,
    pages_data: list[tuple[int, str, list[dict[str, Any]]]],
) -> None:
    if model.impression:
        _save_observation_with_evidence(
            run=run,
            doc=doc,
            segment=segment,
            concept_code="ONCO.IMG.IMPRESSION",
            terminology_system="INTERNAL_ONCO",
            field_path="impression",
            presence_state=PresenceState.PRESENT.value,
            raw_value=model.impression,
            normalized_value=model.impression,
            data_type=ObservationDataType.TEXT.value,
            extraction_method=ExtractionMethod.LLM_STRUCTURED.value,
            criticality=Criticality.IMPORTANT.value,
            pages_data=pages_data,
            search_terms=[model.impression],
            observation_date=model.examination_date,
        )
    for idx, lesion in enumerate(model.lesions):
        group = {
            "type": "lesion",
            "index": idx,
            "label": lesion.lesion_identifier or lesion.anatomical_location,
            "certainty": lesion.certainty.value,
        }
        _save_observation_with_evidence(
            run=run,
            doc=doc,
            segment=segment,
            concept_code="ONCO.IMG.LESION",
            terminology_system="INTERNAL_ONCO",
            field_path=f"lesions[{idx}]",
            presence_state=PresenceState.PRESENT.value,
            raw_value=lesion.model_dump(mode="json"),
            normalized_value=lesion.model_dump(mode="json"),
            data_type=ObservationDataType.TEXT.value,
            extraction_method=ExtractionMethod.LLM_STRUCTURED.value,
            criticality=Criticality.CRITICAL.value,
            pages_data=pages_data,
            search_terms=[lesion.anatomical_location, lesion.invasion_notes or ""],
            entity_group=group,
            observation_date=model.examination_date,
        )
