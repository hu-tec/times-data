import argparse
import csv
import hashlib
import shutil
from pathlib import Path
from collections import defaultdict
from datetime import datetime


def resolve_output_root(output_path: Path) -> Path:
    """
    결과 루트를 정규화한다.
    사용자가 지정한 output 경로를 그대로 결과 루트로 사용해
    Sort_Complete가 중첩 생성되지 않도록 한다.
    """
    return output_path.resolve()


def sha256_file(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """
    파일의 SHA-256 해시값을 계산한다.
    대용량 파일 처리를 위해 chunk 단위로 읽는다.
    """
    h = hashlib.sha256()

    with file_path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)

    return h.hexdigest()


def safe_relative_path(file_path: Path, source_root: Path) -> Path:
    """
    원본 폴더 기준 상대 경로를 만든다.
    상대 경로 계산이 실패하면 파일명만 사용한다.
    """
    try:
        return file_path.relative_to(source_root)
    except ValueError:
        return Path(file_path.name)


def make_unique_path(target_path: Path) -> Path:
    """
    복사 대상 경로에 같은 이름이 이미 있을 경우,
    파일명 뒤에 _copy1, _copy2 등을 붙여 충돌을 방지한다.
    """
    if not target_path.exists():
        return target_path

    stem = target_path.stem
    suffix = target_path.suffix
    parent = target_path.parent

    counter = 1
    while True:
        new_path = parent / f"{stem}_copy{counter}{suffix}"
        if not new_path.exists():
            return new_path
        counter += 1


def scan_files(source_root: Path, exclude_dirs: list[Path]) -> list[Path]:
    """
    source_root 하위의 모든 파일을 재귀적으로 수집한다.
    exclude_dirs 안에 있는 파일은 제외한다.
    """
    files = []

    for file_path in source_root.rglob("*"):
        if not file_path.is_file():
            continue

        resolved_file = file_path.resolve()

        excluded = False
        for exclude_dir in exclude_dirs:
            try:
                resolved_file.relative_to(exclude_dir.resolve())
                excluded = True
                break
            except ValueError:
                pass

        if not excluded:
            files.append(file_path)

    return files


def group_by_size(files: list[Path]) -> dict[int, list[Path]]:
    """
    같은 크기의 파일끼리 그룹화한다.
    크기가 다른 파일은 SHA가 같을 수 없으므로 해시 계산 대상에서 제외한다.
    """
    size_map = defaultdict(list)

    for file_path in files:
        try:
            size = file_path.stat().st_size
            size_map[size].append(file_path)
        except OSError as e:
            print(f"[ERROR] 파일 크기 확인 실패: {file_path} / {e}")

    return {
        size: paths
        for size, paths in size_map.items()
        if len(paths) >= 2
    }


def group_by_hash(size_groups: dict[int, list[Path]]) -> dict[str, list[Path]]:
    """
    크기가 같은 파일들만 SHA-256 해시를 계산하여 완전 중복 파일을 찾는다.
    """
    hash_map = defaultdict(list)

    total_candidates = sum(len(paths) for paths in size_groups.values())
    processed = 0

    for size, paths in size_groups.items():
        for file_path in paths:
            processed += 1
            print(f"[HASH] {processed}/{total_candidates} - {file_path}")

            try:
                file_hash = sha256_file(file_path)
                hash_map[file_hash].append(file_path)
            except OSError as e:
                print(f"[ERROR] 해시 계산 실패: {file_path} / {e}")

    return {
        file_hash: paths
        for file_hash, paths in hash_map.items()
        if len(paths) >= 2
    }


def write_report(
    report_path: Path,
    duplicate_groups: dict[str, list[Path]],
    source_root: Path,
    duplicate_root: Path,
    copied_records: list[dict],
    dry_run: bool,
):
    """
    중복 파일 탐지 및 복사 결과를 CSV로 저장한다.
    """
    report_path.parent.mkdir(parents=True, exist_ok=True)

    with report_path.open("w", newline="", encoding="utf-8-sig") as csvfile:
        fieldnames = [
            "group_id",
            "sha256",
            "status",
            "file_size_bytes",
            "original_path",
            "relative_path",
            "kept_original_path",
            "duplicate_copy_path",
            "dry_run",
        ]

        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()

        group_id = 1

        for file_hash, paths in duplicate_groups.items():
            sorted_paths = sorted(paths, key=lambda p: str(p).lower())
            kept_file = sorted_paths[0]

            for idx, file_path in enumerate(sorted_paths):
                status = "KEEP_ORIGINAL" if idx == 0 else "DUPLICATE"

                relative_path = safe_relative_path(file_path, source_root)
                duplicate_copy_path = ""

                if status == "DUPLICATE":
                    matched = next(
                        (
                            record
                            for record in copied_records
                            if record["original_path"] == str(file_path)
                        ),
                        None,
                    )
                    if matched:
                        duplicate_copy_path = matched["duplicate_copy_path"]
                    else:
                        duplicate_copy_path = str(duplicate_root / relative_path)

                writer.writerow({
                    "group_id": group_id,
                    "sha256": file_hash,
                    "status": status,
                    "file_size_bytes": file_path.stat().st_size,
                    "original_path": str(file_path),
                    "relative_path": str(relative_path),
                    "kept_original_path": str(kept_file),
                    "duplicate_copy_path": duplicate_copy_path,
                    "dry_run": dry_run,
                })

            group_id += 1


def copy_duplicates(
    duplicate_groups: dict[str, list[Path]],
    source_root: Path,
    duplicate_root: Path,
    execute: bool,
) -> list[dict]:
    """
    각 중복 그룹에서 첫 번째 파일은 원본 유지 대상으로 보고,
    나머지 중복 파일만 duplicate_root 아래로 복사한다.
    """
    copied_records = []

    for file_hash, paths in duplicate_groups.items():
        sorted_paths = sorted(paths, key=lambda p: str(p).lower())

        kept_file = sorted_paths[0]
        duplicate_files = sorted_paths[1:]

        print("\n[DUPLICATE GROUP]")
        print(f"SHA-256: {file_hash}")
        print(f"KEEP: {kept_file}")

        for duplicate_file in duplicate_files:
            relative_path = safe_relative_path(duplicate_file, source_root)
            target_path = duplicate_root / relative_path
            target_path = make_unique_path(target_path)

            print(f"DUPLICATE: {duplicate_file}")
            print(f"    COPY TO: {target_path}")

            copied_records.append({
                "sha256": file_hash,
                "kept_original_path": str(kept_file),
                "original_path": str(duplicate_file),
                "duplicate_copy_path": str(target_path),
            })

            if execute:
                target_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(duplicate_file, target_path)

    return copied_records


def main():
    parser = argparse.ArgumentParser(
        description="하위 폴더 전체에서 SHA-256 기반 완전 중복 파일을 탐지하고, 중복 파일을 지정 폴더로 복사하는 스크립트"
    )

    parser.add_argument(
        "source",
        help="스캔할 원본 폴더 경로"
    )

    parser.add_argument(
        "output",
        help="중복 파일 복사본과 보고서를 저장할 결과 루트 경로 (예: D:\\...\\Sort_Complete)"
    )

    parser.add_argument(
        "--execute",
        action="store_true",
        help="실제 복사를 수행한다. 이 옵션이 없으면 DRY-RUN만 실행한다."
    )

    args = parser.parse_args()

    source_root = Path(args.source).resolve()
    output_root = resolve_output_root(Path(args.output))

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    duplicate_root = output_root / "_Duplicates_SHA"
    report_root = output_root / "_Reports"
    report_path = report_root / f"exact_duplicates_sha_{timestamp}.csv"

    if not source_root.exists() or not source_root.is_dir():
        raise ValueError(f"원본 폴더가 존재하지 않거나 폴더가 아닙니다: {source_root}")

    exclude_dirs = [
        output_root,
    ]

    print("=" * 80)
    print("SHA 기반 완전 중복 파일 탐지 스크립트")
    print("=" * 80)
    print(f"원본 폴더: {source_root}")
    print(f"결과 폴더: {output_root}")
    print(f"중복 복사 폴더: {duplicate_root}")
    print(f"보고서 경로: {report_path}")
    print(f"실제 복사 실행 여부: {args.execute}")
    print("=" * 80)

    if not args.execute:
        print("[DRY-RUN] 실제 파일 복사는 수행하지 않습니다.")
        print("[DRY-RUN] 실제 복사를 원하면 --execute 옵션을 붙이세요.")
        print("=" * 80)

    print("\n[1단계] 파일 목록 수집 중...")
    files = scan_files(source_root, exclude_dirs)
    print(f"전체 파일 수: {len(files)}")

    print("\n[2단계] 파일 크기 기준 중복 후보 선별 중...")
    size_groups = group_by_size(files)
    size_candidate_count = sum(len(paths) for paths in size_groups.values())
    print(f"동일 크기 후보 그룹 수: {len(size_groups)}")
    print(f"동일 크기 후보 파일 수: {size_candidate_count}")

    if not size_groups:
        print("\n동일 크기 파일이 없어 완전 중복 후보가 없습니다.")
        report_root.mkdir(parents=True, exist_ok=True)
        with report_path.open("w", newline="", encoding="utf-8-sig") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(["message"])
            writer.writerow(["동일 크기 파일이 없어 완전 중복 후보가 없습니다."])
        print(f"보고서 저장 완료: {report_path}")
        return

    print("\n[3단계] SHA-256 해시 계산 중...")
    duplicate_groups = group_by_hash(size_groups)

    duplicate_group_count = len(duplicate_groups)
    duplicate_file_count = sum(len(paths) for paths in duplicate_groups.values())
    duplicate_copy_count = sum(len(paths) - 1 for paths in duplicate_groups.values())

    print("\n[4단계] 중복 탐지 결과")
    print(f"완전 중복 그룹 수: {duplicate_group_count}")
    print(f"완전 중복에 포함된 전체 파일 수: {duplicate_file_count}")
    print(f"복사 대상 중복 파일 수: {duplicate_copy_count}")

    if not duplicate_groups:
        print("\nSHA-256 기준 완전 중복 파일이 없습니다.")
        write_report(
            report_path=report_path,
            duplicate_groups=duplicate_groups,
            source_root=source_root,
            duplicate_root=duplicate_root,
            copied_records=[],
            dry_run=not args.execute,
        )
        print(f"보고서 저장 완료: {report_path}")
        return

    print("\n[5단계] 중복 파일 복사 처리")
    copied_records = copy_duplicates(
        duplicate_groups=duplicate_groups,
        source_root=source_root,
        duplicate_root=duplicate_root,
        execute=args.execute,
    )

    print("\n[6단계] CSV 보고서 저장")
    write_report(
        report_path=report_path,
        duplicate_groups=duplicate_groups,
        source_root=source_root,
        duplicate_root=duplicate_root,
        copied_records=copied_records,
        dry_run=not args.execute,
    )

    print("\n완료")
    print("=" * 80)
    print(f"전체 파일 수: {len(files)}")
    print(f"완전 중복 그룹 수: {duplicate_group_count}")
    print(f"복사 대상 중복 파일 수: {duplicate_copy_count}")
    print(f"보고서 저장 위치: {report_path}")

    if args.execute:
        print(f"중복 파일 복사 위치: {duplicate_root}")
    else:
        print("DRY-RUN 완료: 실제 복사는 수행하지 않았습니다.")
        print("실제 복사를 원하면 같은 명령어 뒤에 --execute를 붙이세요.")

    print("=" * 80)


if __name__ == "__main__":
    main()
