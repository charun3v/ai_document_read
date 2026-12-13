"""Benchmark CLI evaluating classification and extraction accuracy on a golden dataset."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from ai_engine.classifiers.document_classifier import classify_document_text
from ai_engine.extractors.clinical_llm_extractor import (
    extract_ct_report_with_llm,
    extract_histopathology_with_llm,
)
from ai_engine.extractors.lab_table_parser import parse_lab_report
from ai_engine.llm.client import InferenceUnavailableError, OllamaClient
from django.core.management.base import BaseCommand, CommandParser


class Command(BaseCommand):
    help = "Evaluate document classification and extraction against a golden synthetic dataset."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dataset",
            default="evaluation/v1/golden_cases.json",
            help="Path to golden JSON dataset file.",
        )
        parser.add_argument(
            "--model",
            default="qwen2.5:3b",
            help="Local Ollama model identifier for LLM cases.",
        )
        parser.add_argument(
            "--skip-llm",
            action="store_true",
            help="Evaluate only deterministic classification and lab extraction cases.",
        )
        parser.add_argument(
            "--num-gpu",
            type=int,
            default=None,
            help="Optional Ollama num_gpu override (e.g., 0 for CPU-only execution).",
        )

    def handle(self, *args: object, **options: object) -> None:
        dataset_path = Path(str(options["dataset"]))
        model_id = str(options["model"])
        skip_llm = bool(options["skip_llm"])

        cases: list[dict[str, Any]] = json.loads(dataset_path.read_text(encoding="utf-8"))
        clf_total = 0
        clf_correct = 0
        lab_total = 0
        lab_exact = 0
        llm_total = 0
        llm_valid = 0
        not_reported_total = 0
        not_reported_correct = 0

        llm_client = OllamaClient(num_gpu=options.get("num_gpu"))  # type: ignore[arg-type]

        for case in cases:
            t0 = time.monotonic()
            text = case["text"]
            expected_type = case["expected_doc_type"]
            clf_res = classify_document_text(text)
            clf_total += 1
            if clf_res.doc_type_code == expected_type:
                clf_correct += 1

            if expected_type in {"LAB_CBC", "LAB_RENAL_BIOCHEM"}:
                model_out, _ = parse_lab_report(
                    doc_type_code=expected_type, page_texts=[(1, text)]
                )
                by_name = {
                    o.standardized_name: o.standardized_value for o in model_out.observations
                }
                for exp_key, exp_val in case.get("expected_values", {}).items():
                    lab_total += 1
                    if by_name.get(exp_key) == exp_val:
                        lab_exact += 1
            elif not skip_llm and expected_type in {"PATH_HISTOPATHOLOGY", "IMG_CT_REPORT"}:
                llm_total += 1
                try:
                    if expected_type == "PATH_HISTOPATHOLOGY":
                        path_out, _ = extract_histopathology_with_llm(
                            llm_client=llm_client,
                            model_identifier=model_id,
                            document_text=text,
                        )
                        llm_valid += 1
                        if case.get("expect_pni_not_reported") and path_out.specimens:
                            not_reported_total += 1
                            if path_out.specimens[0].perineural_invasion.value == "NOT_REPORTED":
                                not_reported_correct += 1
                    else:
                        extract_ct_report_with_llm(
                            llm_client=llm_client,
                            model_identifier=model_id,
                            document_text=text,
                        )
                        llm_valid += 1
                except InferenceUnavailableError as exc:
                    self.stdout.write(self.style.WARNING(f"{case['id']}: {exc}"))
                except Exception as exc:
                    self.stdout.write(self.style.ERROR(f"{case['id']} invalid: {exc}"))

            elapsed_ms = int((time.monotonic() - t0) * 1000)
            self.stdout.write(
                f"[{case['id']}] expected={expected_type} "
                f"got={clf_res.doc_type_code} ({elapsed_ms}ms)"
            )

        self.stdout.write(
            f"\nSummary: classification={clf_correct}/{clf_total}, "
            f"lab_exact={lab_exact}/{lab_total}, "
            f"llm_schema_valid={llm_valid}/{llm_total}, "
            f"not_reported_ok={not_reported_correct}/{not_reported_total}"
        )
