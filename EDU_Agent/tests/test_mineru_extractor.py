"""MinerU 数据管道的离线单元测试，不会启动模型解析。"""

from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from edu_agent.data_pipeline.mineru_extractor import (
    MinerUPipelineConfig,
    UnsafeArchiveError,
    build_outputs,
    extract_page_text,
    remove_pinyin,
    safe_extract_zip,
)


class PinyinCleaningTests(unittest.TestCase):
    def test_removes_standalone_and_inline_pinyin(self) -> None:
        source = "zhS\n我们要尝尝我fEn们的新花生。\n它埋在地liP里。"
        expected = "我们的新花生。\n它埋在地里。"
        actual = remove_pinyin(source)
        self.assertEqual(expected, actual)

    def test_preserves_english_whitelist(self) -> None:
        source = "PDF 与 OCR 用于 EDU Agent，旁边有 pinyin。"
        actual = remove_pinyin(source, {"PDF", "OCR"})
        self.assertEqual("PDF 与 OCR 用于 ，旁边有 。", actual)


class PageExtractionTests(unittest.TestCase):
    def test_excludes_header_footer_and_page_number(self) -> None:
        page = {
            "blocks": [
                {"type": "header", "content": "出版社"},
                {"type": "paragraph_title", "content": "示儿"},
                {"type": "text", "content": "死去元知万事空"},
                {"type": "page_number", "content": "50"},
                {"type": "footer", "content": "人民教育出版社"},
            ]
        }
        text, counts = extract_page_text(page)
        self.assertEqual("示儿\n\n死去元知万事空", text)
        self.assertEqual(1, counts["header"])
        self.assertEqual(1, counts["text"])


class ArchiveSafetyTests(unittest.TestCase):
    def test_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            archive_path = root / "unsafe.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("../outside.txt", "unsafe")
            destination = root / "extracted"
            with self.assertRaises(UnsafeArchiveError):
                safe_extract_zip(archive_path, destination, root)
            self.assertFalse((root.parent / "outside.txt").exists())


class OutputBuildingTests(unittest.TestCase):
    def test_builds_clean_pages_jsonl_and_quality_report(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_pdf = root / "教材.pdf"
            input_pdf.write_bytes(b"%PDF-test")
            structured_path = root / "structured_content.json"
            structured_path.write_text(
                json.dumps(
                    {
                        "pages": [
                            {
                                "page_idx": 0,
                                "blocks": [
                                    {"type": "header", "content": "出版社"},
                                    {
                                        "type": "text",
                                        "content": "我fEn们学习落花生。",
                                    },
                                ],
                            },
                            {
                                "page_idx": 1,
                                "blocks": [
                                    {
                                        "type": "text",
                                        "content": "示儿\n死去元知万事空",
                                    }
                                ],
                            },
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            output_root = root / "output"
            config = MinerUPipelineConfig(
                verify_models=False,
                suspicious_page_cjk_threshold=1,
            )
            result = build_outputs(
                structured_path,
                input_pdf,
                output_root,
                config,
                source_sha256="test-sha256",
                document_id="chinese_fifth_1",
                metadata={"subject": "语文", "grade": 5, "semester": 1},
            )
            clean_page = (
                output_root / "processed" / "page_text_clean" / "page_001.txt"
            ).read_text(encoding="utf-8")
            self.assertEqual("我们学习落花生。", clean_page)
            jsonl_lines = Path(result["pages_jsonl"]).read_text(
                encoding="utf-8"
            ).splitlines()
            self.assertEqual(2, len(jsonl_lines))
            first_record = json.loads(jsonl_lines[0])
            self.assertEqual(1, first_record["pdf_page"])
            self.assertEqual("语文", first_record["subject"])
            self.assertEqual("passed", result["quality_status"])


if __name__ == "__main__":
    unittest.main()
