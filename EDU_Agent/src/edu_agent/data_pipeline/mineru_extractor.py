"""将教材 PDF 转换为可供 RAG 使用的结构化文本。

职责边界：
1. 调用 MinerU 完成 PDF 解析；
2. 从 structured_content.json 提取逐页文本；
3. 过滤页眉、页脚、页码和拼音；
4. 输出原始文本、清洗文本、分页 JSONL 与质量报告。

文本切块、Embedding 和向量数据库写入由后续流水线负责。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

LOGGER = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[3]

PINYIN_PATTERN = re.compile(
    r"[A-Za-z\u00C0-\u024F\u1E00-\u1EFF\u0300-\u036F]+"
)
CJK_PATTERN = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF]")
SAFE_DOCUMENT_ID = re.compile(r"[^0-9A-Za-z_.\-\u3400-\u4DBF\u4E00-\u9FFF]+")


class PipelineError(RuntimeError):
    """数据处理流水线基础异常。"""


class EnvironmentCheckError(PipelineError):
    """输入文件、MinerU 命令或模型不可用。"""


class MinerUExecutionError(PipelineError):
    """MinerU 子进程执行失败。"""


class UnsafeArchiveError(PipelineError):
    """ZIP 包含越界路径或解压目标不安全。"""


class QualityGateError(PipelineError):
    """严格质量门禁未通过。"""


@dataclass(slots=True)
class MinerUPipelineConfig:
    """MinerU 教材处理配置。"""

    mineru_kit: Path | None = None
    tier: str = "basic"
    ocr_mode: str = "auto"
    overwrite: bool = False
    verify_models: bool = True
    remove_pinyin: bool = True
    strict_quality: bool = False
    suspicious_page_cjk_threshold: int = 10
    excluded_block_types: set[str] = field(
        default_factory=lambda: {"header", "footer", "page_number"}
    )
    english_whitelist: set[str] = field(
        default_factory=lambda: {"AI", "RAG", "PDF", "OCR"}
    )

    def __post_init__(self) -> None:
        if self.tier != "basic":
            raise ValueError("当前生产流程只允许使用已通过测试的 basic 档。")
        if self.ocr_mode not in {"auto", "txt", "ocr"}:
            raise ValueError(f"不支持的 OCR 模式：{self.ocr_mode}")
        if self.suspicious_page_cjk_threshold < 0:
            raise ValueError("可疑短页阈值不能小于 0。")
        if self.mineru_kit is not None:
            self.mineru_kit = Path(self.mineru_kit)
        self.english_whitelist = {
            token.upper() for token in self.english_whitelist if token
        }


def utc_now() -> str:
    """返回 ISO 8601 格式的 UTC 时间。"""
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """流式计算文件 SHA-256，避免把整本 PDF 一次读入内存。"""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_text(path: Path, content: str) -> None:
    """先写临时文件再原子替换，避免中断后留下半个结果文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2))


def resolve_mineru_kit(explicit_path: Path | None = None) -> Path:
    """按显式参数、环境变量、PATH、项目虚拟环境的顺序定位 MinerU。"""
    candidates: list[Path] = []
    if explicit_path is not None:
        candidates.append(Path(explicit_path))

    environment_path = os.environ.get("MINERU_KIT_PATH")
    if environment_path:
        candidates.append(Path(environment_path))

    executable = shutil.which("mineru-kit")
    if executable:
        candidates.append(Path(executable))

    candidates.append(PROJECT_ROOT / ".mineru" / "Scripts" / "mineru-kit.exe")
    candidates.append(PROJECT_ROOT / ".mineru" / "bin" / "mineru-kit")

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()

    checked = "\n".join(f"- {candidate}" for candidate in candidates)
    raise EnvironmentCheckError(f"没有找到 mineru-kit，已检查：\n{checked}")


def run_command(
    command: Sequence[str],
    *,
    stream_output: bool = True,
) -> tuple[int, str]:
    """运行外部命令，统一处理 UTF-8 输出并保留完整日志。"""
    environment = os.environ.copy()
    environment["PYTHONUTF8"] = "1"
    process = subprocess.Popen(
        list(command),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=environment,
        bufsize=1,
    )
    lines: list[str] = []
    assert process.stdout is not None
    for line in process.stdout:
        lines.append(line)
        if stream_output:
            print(line, end="")
    return process.wait(), "".join(lines)


def verify_environment(input_pdf: Path, config: MinerUPipelineConfig) -> Path:
    """检查输入 PDF、MinerU 命令和 Basic ONNX 模型。"""
    input_pdf = input_pdf.resolve()
    if not input_pdf.is_file():
        raise EnvironmentCheckError(f"没有找到输入 PDF：{input_pdf}")
    if input_pdf.suffix.lower() != ".pdf":
        raise EnvironmentCheckError(f"输入文件不是 PDF：{input_pdf}")

    mineru_kit = resolve_mineru_kit(config.mineru_kit)
    if not config.verify_models:
        return mineru_kit

    verify_command = [
        str(mineru_kit),
        "models",
        "verify",
        "--tier",
        "basic",
        "--small-backend",
        "onnx",
    ]
    return_code, output = run_command(verify_command, stream_output=False)
    if return_code != 0:
        raise EnvironmentCheckError(
            "Basic ONNX 模型校验失败。请先执行模型下载或检查 MinerU 配置。\n"
            + output[-2000:]
        )
    LOGGER.info("MinerU 与 Basic ONNX 模型检查通过。")
    return mineru_kit


def _parse_signature(
    input_pdf: Path,
    source_sha256: str,
    config: MinerUPipelineConfig,
) -> dict[str, Any]:
    return {
        "source_pdf": str(input_pdf.resolve()),
        "source_sha256": source_sha256,
        "tier": config.tier,
        "ocr_mode": config.ocr_mode,
    }


def run_mineru(
    input_pdf: Path,
    output_root: Path,
    mineru_kit: Path,
    config: MinerUPipelineConfig,
    source_sha256: str,
) -> dict[str, Any]:
    """调用 MinerU 解析完整 PDF，并通过签名避免误用旧结果。"""
    mineru_dir = output_root / "intermediate" / "mineru"
    mineru_dir.mkdir(parents=True, exist_ok=True)
    zip_path = mineru_dir / "basic.zip"
    log_path = mineru_dir / "mineru.log"
    metadata_path = mineru_dir / "parse_metadata.json"
    expected_signature = _parse_signature(input_pdf, source_sha256, config)

    if zip_path.is_file() and zip_path.stat().st_size > 0 and not config.overwrite:
        if not metadata_path.is_file():
            raise PipelineError(
                f"发现旧 ZIP 但缺少解析元数据：{zip_path}。"
                "请使用 --overwrite 明确重新解析。"
            )
        existing = json.loads(metadata_path.read_text(encoding="utf-8"))
        actual_signature = {
            key: existing.get(key) for key in expected_signature
        }
        if actual_signature != expected_signature:
            raise PipelineError(
                "已有解析结果与当前 PDF 或配置不一致，请使用 --overwrite。"
            )
        LOGGER.info("复用已有 MinerU 结果：%s", zip_path)
        return {
            "zip_path": zip_path,
            "log_path": log_path,
            "elapsed_seconds": existing.get("elapsed_seconds"),
            "reused": True,
        }

    if zip_path.exists():
        zip_path.unlink()

    temporary_zip = mineru_dir / ".basic.tmp.zip"
    if temporary_zip.exists():
        temporary_zip.unlink()

    command = [
        str(mineru_kit),
        "parse",
        str(input_pdf.resolve()),
        "--output",
        str(temporary_zip),
        "--format",
        "zip",
        "--tier",
        config.tier,
        "--ocr-mode",
        config.ocr_mode,
        "--verbose",
    ]
    LOGGER.info("开始解析完整 PDF：%s", input_pdf)
    start_time = time.perf_counter()
    return_code, output = run_command(command)
    elapsed_seconds = round(time.perf_counter() - start_time, 2)
    atomic_write_text(log_path, output)

    if return_code != 0:
        if temporary_zip.exists():
            temporary_zip.unlink()
        raise MinerUExecutionError(
            f"MinerU 解析失败，退出码 {return_code}。日志：{log_path}"
        )
    if not temporary_zip.is_file() or temporary_zip.stat().st_size == 0:
        raise MinerUExecutionError("MinerU 执行成功但没有生成有效 ZIP。")

    temporary_zip.replace(zip_path)
    metadata = {
        **expected_signature,
        "created_at": utc_now(),
        "elapsed_seconds": elapsed_seconds,
        "mineru_kit": str(mineru_kit),
        "command": command,
    }
    write_json(metadata_path, metadata)
    return {
        "zip_path": zip_path,
        "log_path": log_path,
        "elapsed_seconds": elapsed_seconds,
        "reused": False,
    }


def safe_extract_zip(
    zip_path: Path,
    destination: Path,
    allowed_parent: Path,
) -> None:
    """校验所有成员路径后解压，并限制目标必须位于指定父目录内。"""
    destination = destination.resolve()
    allowed_parent = allowed_parent.resolve()
    if destination.parent != allowed_parent:
        raise UnsafeArchiveError(f"不允许的解压目标：{destination}")

    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            member_path = (destination / member.filename).resolve()
            if member_path != destination and destination not in member_path.parents:
                shutil.rmtree(destination)
                raise UnsafeArchiveError(f"ZIP 包含越界路径：{member.filename}")
        archive.extractall(destination)


def find_structured_content(root: Path) -> Path:
    """查找唯一的 structured_content.json。"""
    matches = sorted(root.rglob("structured_content.json"))
    if not matches:
        raise PipelineError(f"MinerU 结果中没有 structured_content.json：{root}")
    if len(matches) > 1:
        raise PipelineError(f"发现多个 structured_content.json：{matches}")
    return matches[0]


def recurse_text(value: Any) -> str:
    """递归读取 MinerU 文本块中的文字内容。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "\n".join(filter(None, (recurse_text(item) for item in value)))
    if isinstance(value, dict):
        supported_keys = (
            "text",
            "content",
            "markdown",
            "caption",
            "children",
            "blocks",
        )
        return "\n".join(
            filter(
                None,
                (recurse_text(value[key]) for key in supported_keys if key in value),
            )
        )
    return str(value).strip()


def extract_page_text(
    page: Mapping[str, Any],
    excluded_block_types: Iterable[str] = ("header", "footer", "page_number"),
) -> tuple[str, dict[str, int]]:
    """按照 MinerU 块顺序合并一页文字，并返回块类型统计。"""
    excluded = set(excluded_block_types)
    text_parts: list[str] = []
    block_counts: Counter[str] = Counter()
    for block in page.get("blocks", []):
        block_type = str(block.get("type", "unknown"))
        block_counts[block_type] += 1
        if block_type in excluded:
            continue
        block_text = recurse_text(block.get("content"))
        if block_text:
            text_parts.append(block_text)
    return "\n\n".join(text_parts).strip(), dict(block_counts)


def count_pinyin_fragments(text: str, whitelist: Iterable[str] = ()) -> int:
    """统计将被删除的拉丁字符片段。"""
    allowed = {token.upper() for token in whitelist}
    return sum(
        match.group(0).upper() not in allowed
        for match in PINYIN_PATTERN.finditer(text)
    )


def remove_pinyin(text: str, whitelist: Iterable[str] = ()) -> str:
    """删除拼音及拉丁字符片段，同时保留指定英文白名单。"""
    allowed = {token.upper() for token in whitelist}

    def replace_latin(match: re.Match[str]) -> str:
        token = match.group(0)
        return token if token.upper() in allowed else ""

    cleaned_lines: list[str] = []
    previous_blank = False
    for source_line in text.splitlines():
        line = PINYIN_PATTERN.sub(replace_latin, source_line)
        line = re.sub(r"[ \t]{2,}", " ", line).strip()
        if line:
            cleaned_lines.append(line)
            previous_blank = False
        elif cleaned_lines and not previous_blank:
            cleaned_lines.append("")
            previous_blank = True
    return "\n".join(cleaned_lines).strip()


def _clean_document_id(value: str) -> str:
    cleaned = SAFE_DOCUMENT_ID.sub("_", value).strip("._-")
    if not cleaned:
        raise ValueError("document_id 清洗后为空。")
    return cleaned


def _clear_page_files(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for page_file in directory.glob("page_*.txt"):
        page_file.unlink()


def build_outputs(
    structured_content_path: Path,
    input_pdf: Path,
    output_root: Path,
    config: MinerUPipelineConfig,
    *,
    source_sha256: str,
    document_id: str | None = None,
    metadata: Mapping[str, Any] | None = None,
    parse_result: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """从 MinerU 结构化结果生成正式的逐页文本和 RAG JSONL。"""
    document_id = _clean_document_id(document_id or input_pdf.stem)
    document_metadata = dict(metadata or {})
    structured_data = json.loads(
        structured_content_path.read_text(encoding="utf-8")
    )
    pages = sorted(
        structured_data.get("pages", []),
        key=lambda page: int(page.get("page_idx", 0)),
    )
    if not pages:
        raise PipelineError("structured_content.json 中没有页面数据。")

    processed_dir = output_root / "processed"
    raw_page_dir = processed_dir / "page_text_raw"
    clean_page_dir = processed_dir / "page_text_clean"
    _clear_page_files(raw_page_dir)
    _clear_page_files(clean_page_dir)

    records: list[dict[str, Any]] = []
    combined_pages: list[str] = []
    empty_pages: list[int] = []
    suspicious_short_pages: list[int] = []
    duplicate_page_indexes: list[int] = []
    seen_page_indexes: set[int] = set()
    replacement_characters = 0
    removed_pinyin_fragments = 0

    for page in pages:
        page_index = int(page.get("page_idx", 0))
        pdf_page = page_index + 1
        if page_index in seen_page_indexes:
            duplicate_page_indexes.append(pdf_page)
        seen_page_indexes.add(page_index)

        raw_text, block_counts = extract_page_text(
            page,
            config.excluded_block_types,
        )
        page_removed_fragments = count_pinyin_fragments(
            raw_text,
            config.english_whitelist,
        )
        clean_text = (
            remove_pinyin(raw_text, config.english_whitelist)
            if config.remove_pinyin
            else raw_text
        )
        cjk_count = len(CJK_PATTERN.findall(clean_text))
        page_replacement_characters = clean_text.count("�")
        removed_pinyin_fragments += page_removed_fragments
        replacement_characters += page_replacement_characters

        if not clean_text:
            empty_pages.append(pdf_page)
        elif cjk_count < config.suspicious_page_cjk_threshold:
            suspicious_short_pages.append(pdf_page)

        atomic_write_text(raw_page_dir / f"page_{pdf_page:03d}.txt", raw_text)
        atomic_write_text(clean_page_dir / f"page_{pdf_page:03d}.txt", clean_text)
        combined_pages.append(
            f"===== PDF 第 {pdf_page} 页 =====\n{clean_text}"
        )
        records.append(
            {
                "document_id": document_id,
                "source": input_pdf.name,
                "source_sha256": source_sha256,
                "pdf_page": pdf_page,
                "text": clean_text,
                "raw_text_chars": len(raw_text),
                "clean_text_chars": len(clean_text),
                "cjk_chars": cjk_count,
                "removed_pinyin_fragments": page_removed_fragments,
                "replacement_characters": page_replacement_characters,
                "parser": "mineru",
                "parser_tier": config.tier,
                "ocr_mode": config.ocr_mode,
                "cleaning_version": "1.0",
                "block_counts": block_counts,
                **document_metadata,
            }
        )

    combined_text_path = processed_dir / "document.clean.txt"
    jsonl_path = processed_dir / "document.pages.jsonl"
    quality_path = processed_dir / "quality_report.json"
    manifest_path = output_root / "manifest.json"
    atomic_write_text(combined_text_path, "\n\n".join(combined_pages))
    atomic_write_text(
        jsonl_path,
        "".join(
            json.dumps(record, ensure_ascii=False) + "\n" for record in records
        ),
    )

    quality_issues: list[str] = []
    if empty_pages:
        quality_issues.append("存在清洗后空白页")
    if duplicate_page_indexes:
        quality_issues.append("存在重复页面索引")
    if replacement_characters:
        quality_issues.append("存在 Unicode 替换字符")
    quality_status = "warning" if quality_issues else "passed"
    quality_report = {
        "status": quality_status,
        "issues": quality_issues,
        "page_count": len(pages),
        "empty_pages": empty_pages,
        "duplicate_page_indexes": duplicate_page_indexes,
        "suspicious_short_pages": suspicious_short_pages,
        "replacement_characters": replacement_characters,
        "removed_pinyin_fragments": removed_pinyin_fragments,
    }
    write_json(quality_path, quality_report)

    manifest = {
        "created_at": utc_now(),
        "document_id": document_id,
        "source_pdf": str(input_pdf.resolve()),
        "source_sha256": source_sha256,
        "pipeline": {
            "parser": "mineru",
            "tier": config.tier,
            "ocr_mode": config.ocr_mode,
            "remove_pinyin": config.remove_pinyin,
            "english_whitelist": sorted(config.english_whitelist),
            "excluded_block_types": sorted(config.excluded_block_types),
            "cleaning_version": "1.0",
        },
        "document_metadata": document_metadata,
        "parse": dict(parse_result or {}),
        "quality": quality_report,
        "outputs": {
            "raw_page_directory": str(raw_page_dir),
            "clean_page_directory": str(clean_page_dir),
            "combined_text": str(combined_text_path),
            "pages_jsonl": str(jsonl_path),
            "quality_report": str(quality_path),
        },
    }
    write_json(manifest_path, manifest)

    result = {
        "document_id": document_id,
        "page_count": len(pages),
        "quality_status": quality_status,
        "manifest": str(manifest_path),
        "combined_text": str(combined_text_path),
        "pages_jsonl": str(jsonl_path),
        "raw_page_directory": str(raw_page_dir),
        "clean_page_directory": str(clean_page_dir),
        "quality_report": str(quality_path),
    }
    if config.strict_quality and quality_status != "passed":
        raise QualityGateError(
            f"质量门禁未通过：{'；'.join(quality_issues)}。报告：{quality_path}"
        )
    return result


def process_pdf(
    input_pdf: str | Path,
    output_dir: str | Path,
    config: MinerUPipelineConfig | None = None,
    *,
    document_id: str | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """执行完整的 PDF → MinerU → 清洗文本 → RAG JSONL 流程。"""
    config = config or MinerUPipelineConfig()
    input_path = Path(input_pdf).resolve()
    output_root = Path(output_dir).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    mineru_kit = verify_environment(input_path, config)
    source_sha256 = sha256_file(input_path)
    parse_result = run_mineru(
        input_path,
        output_root,
        mineru_kit,
        config,
        source_sha256,
    )

    intermediate_dir = output_root / "intermediate"
    extracted_dir = intermediate_dir / "mineru_extracted"
    intermediate_dir.mkdir(parents=True, exist_ok=True)
    safe_extract_zip(
        Path(parse_result["zip_path"]),
        extracted_dir,
        intermediate_dir,
    )
    structured_content_path = find_structured_content(extracted_dir)
    serializable_parse_result = {
        key: str(value) if isinstance(value, Path) else value
        for key, value in parse_result.items()
    }
    return build_outputs(
        structured_content_path,
        input_path,
        output_root,
        config,
        source_sha256=source_sha256,
        document_id=document_id,
        metadata=metadata,
        parse_result=serializable_parse_result,
    )


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="使用 MinerU Basic 解析教材并生成 RAG 分页 JSONL。"
    )
    parser.add_argument("--input", required=True, type=Path, help="输入 PDF 路径")
    parser.add_argument("--output", required=True, type=Path, help="输出目录")
    parser.add_argument("--mineru-kit", type=Path, help="mineru-kit 可执行文件")
    parser.add_argument("--document-id", help="稳定的文档 ID，默认使用文件名")
    parser.add_argument("--subject", default="语文", help="学科元数据")
    parser.add_argument("--grade", type=int, help="年级元数据")
    parser.add_argument("--semester", type=int, choices=(1, 2), help="学期元数据")
    parser.add_argument("--edition", help="教材版本元数据，例如人教版")
    parser.add_argument("--overwrite", action="store_true", help="重新运行 MinerU")
    parser.add_argument(
        "--keep-pinyin",
        action="store_true",
        help="保留拼音，不执行拉丁字符清洗",
    )
    parser.add_argument(
        "--keep-english",
        action="append",
        default=[],
        metavar="TOKEN",
        help="额外保留的英文词，可重复传入",
    )
    parser.add_argument(
        "--skip-model-check",
        action="store_true",
        help="跳过 MinerU 模型校验",
    )
    parser.add_argument(
        "--strict-quality",
        action="store_true",
        help="存在空白页、重复页或乱码时返回失败",
    )
    parser.add_argument("--verbose", action="store_true", help="显示调试日志")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_argument_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    whitelist = {"AI", "RAG", "PDF", "OCR", *args.keep_english}
    config = MinerUPipelineConfig(
        mineru_kit=args.mineru_kit,
        overwrite=args.overwrite,
        verify_models=not args.skip_model_check,
        remove_pinyin=not args.keep_pinyin,
        strict_quality=args.strict_quality,
        english_whitelist=whitelist,
    )
    metadata = {
        key: value
        for key, value in {
            "subject": args.subject,
            "grade": args.grade,
            "semester": args.semester,
            "edition": args.edition,
        }.items()
        if value is not None
    }
    try:
        result = process_pdf(
            args.input,
            args.output,
            config,
            document_id=args.document_id,
            metadata=metadata,
        )
    except (PipelineError, OSError, ValueError, json.JSONDecodeError) as error:
        LOGGER.error("教材处理失败：%s", error)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
