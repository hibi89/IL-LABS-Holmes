"""IL LABS 로컬 접수와 대조. 판매, 메시지 전송, 심사 판정 발급 기능은 없다."""
import argparse
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))
AXES = ("수요", "대안", "가격", "첫사용", "정확성", "반례", "복구", "권리와정보", "판매약속", "사후지원")
REVIEWER = "셜록 홈즈"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def distinct(pairs):
    require(len(pairs) == len(dict(pairs)), "중복 필드")
    return dict(pairs)


def read(data):
    value = json.loads(data.decode("utf-8-sig"), object_pairs_hook=distinct)
    require(type(value) is dict, "기록 형식 오류")
    return value


def check_id(product):
    require(re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,63}", product)
            and not re.fullmatch(r"CON|PRN|AUX|NUL|COM\d|LPT\d", product), "상품 ID는 영문 대문자·숫자·-·_ 사용")
    return product


def fingerprint(path):
    p = Path(path)
    require(p.is_file(), f"파일 누락 {p.name}")
    before = p.stat()
    require(before.st_size > 0, f"빈 파일 {p.name}")
    with p.open("rb") as raw:
        sha = hashlib.file_digest(raw, "sha256").hexdigest()
    after = p.stat()
    require((before.st_size, before.st_mtime_ns, before.st_ino)
            == (after.st_size, after.st_mtime_ns, after.st_ino), "검사 중에 파일이 변경됨")
    return {"파일": p.name, "SHA256": sha}


def target(product, version, channel, price, package, offer):
    check_id(product)
    for value in (version, channel):
        require(value and value == value.strip() and value.isprintable(), "판본·플랫폼 누락 또는 공백")
    require(re.fullmatch(r"[A-Z]{3}(0|[1-9]\d{0,11})(\.\d{1,4})?", price)
            and any(c in "123456789" for c in price), "실제 통화와 가격을 입력 (예 USD100 또는 KRW100000)")
    if "." in price:
        price = price.rstrip("0").rstrip(".")
    files = fingerprint(package), fingerprint(offer)
    require(files[0]["SHA256"] != files[1]["SHA256"], "납품본과 판매 자료는 따로 제출")
    return {"상품": product, "판본": version, "채널": channel, "가격": price, "납품본": files[0], "판매자료": files[1]}


def intake(base, item, package, offer, brief):
    note = fingerprint(brief)
    require(note["SHA256"] not in (item["납품본"]["SHA256"], item["판매자료"]["SHA256"]), "별도 제출서 필요")
    paths = [str(Path(f).absolute()) for f in (package, offer, brief)]
    packet = encode({"대상": item, "제출서": note, "위치": paths})
    key = digest(packet)
    folder = base / "접수" / item["상품"]
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / (key + ".json")
    try:
        with path.open("xb") as out:
            out.write(packet)
    except FileExistsError:
        require(path.read_bytes() == packet, "접수 기록이 달라짐")
    return key


def history(base, product):
    folder = base / "판정" / check_id(product)
    files = sorted(folder.glob("*.json"))
    require(files, "최종 검수 기록 없음")
    prev = None
    for num, file in enumerate(files, 1):
        require(file.name == f"{num:04}.json", "판정 순번 누락 또는 모호함")
        raw = file.read_bytes()
        row = read(raw)
        require(row["상품"] == product and row["심사자"] == REVIEWER and row["직전"] == prev,
                "심사자·대상·판정 이력 불일치")
        require(row["판정"] in ("A", "B", "C", "D", "E", "보류"), "알 수 없는 판정")
        prev = digest(raw)
    return row, prev


def draft(base, product, case):
    """원본을 실행하지 않고 접수 상태에서 변경됐는지 대조한다."""
    check_id(product)
    require(re.fullmatch("[0-9a-f]{64}", case), "접수번호 오류")
    packet = (base / "접수" / product / (case + ".json")).read_bytes()
    require(digest(packet) == case, "접수 기록이 변경됨")
    info = read(packet)
    item = info["대상"]
    package, offer, brief = info["위치"]
    require(item == target(product, item["판본"], item["채널"], item["가격"], package, offer)
            and info["제출서"] == fingerprint(brief), "접수 이후 자료가 변경됨. 새로 접수")
    prev = history(base, product)[1] if any((base / "판정" / product).glob("*.json")) else None
    return {"상품": product, "심사자": REVIEWER, "직전": prev, "검수일": datetime.now(KST).date().isoformat(),
            "판정": "보류", "사유": "독립 검수 전", "재심": "근거 확보 후 검수", "대상": item,
            "접수번호": case, "유효일": "", "미해결차단": ["검수 전"],
            "검수": {name: {"결과": "미확인", "보고서위치": ""} for name in AXES},
            "보고서": {"파일": "", "SHA256": ""}, "증거": {"파일": "", "SHA256": ""}}


def verify(base, item, original="", today=None):
    product = item["상품"]
    row, mark = history(base, product)
    if row["판정"] != "A":
        return 2, f'{row["판정"]} · {row["사유"]} / 재심 {row["재심"]}'
    today = today or datetime.now(KST).date()
    require(date.fromisoformat(row["검수일"]) <= today <= date.fromisoformat(row["유효일"]), "검수 유효기간 밖")
    require(row["미해결차단"] == [] and row["대상"] == item, "차단 사유 또는 상품·판본·채널·가격·파일 불일치")
    case = row["접수번호"]
    require(re.fullmatch("[0-9a-f]{64}", case), "접수번호 오류")
    raw = (base / "접수" / product / (case + ".json")).read_bytes()
    require(digest(raw) == case and read(raw)["대상"] == item, "접수본 불일치")
    checks = row["검수"]
    require(type(checks) is dict and set(checks) == set(AXES), "필수 검수 누락")
    for axis in AXES:
        test = checks[axis]
        ref = test["보고서위치"]
        require(test["결과"] == "통과" and type(ref) is str
                and ref.strip() not in ("", "-", "미확인", "미검증", "예정"), f"{axis} 검증 부족")
    require(row["보고서"]["SHA256"] != row["증거"]["SHA256"], "보고서와 재현 근거 분리 필요")
    for name in ("보고서", "증거"):
        doc = row[name]
        folder = (base / "판정" / product).resolve()
        file = folder / doc["파일"]
        require(file.resolve().parent == folder and fingerprint(file) == doc, f"{name} 변경 또는 누락")
    if original != f"HOLMES A {product} {mark}":
        return 3, "홈즈의 최종 답변 원문과 최신 판정 대조 필요"
    return 0, "A · 판본 및 입력한 원문 지문 일치. 원문 출처와 해당 판매 허가는 별도 확인."


def status(base):
    ids = sorted({p.name for part in ("접수", "판정") for p in (base / part).glob("*") if p.is_dir()})
    for product in ids:
        try:
            row, _ = history(base, product)
            print(product, row["판정"], row["검수일"], row.get("사유", "판매 직전 대조 필수"))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(product, "보류", exc)
        for path in sorted((base / "접수" / product).glob("*.json")):
            print("  접수", path.stem)
    if not ids:
        print("접수 없음 · 어떤 상품도 자동 통과하지 않음")


def main(argv=None, base=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    subs.add_parser("현황", help="최신 기록 요약. 통과 증명이 아님")
    pre = subs.add_parser("초안", help="홈즈용. 보류 상태의 검수 양식만 출력")
    pre.add_argument("상품ID")
    pre.add_argument("접수번호")
    for action in ("접수", "확인"):
        p = subs.add_parser(action)
        for name in ("상품ID", "판본", "채널", "가격", "납품본", "판매자료"):
            p.add_argument(name)
        if action == "접수":
            p.add_argument("제출서")
        else:
            p.add_argument("--원문", default="", help="홈즈의 실제 최종 판정 한 줄")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "현황":
            status(base)
            return 0
        if args.cmd == "초안":
            print(encode(draft(base, args.상품ID, args.접수번호)).decode())
            return 0
        item = target(args.상품ID, args.판본, args.채널, args.가격, args.납품본, args.판매자료)
        if args.cmd == "접수":
            key = intake(base, item, args.납품본, args.판매자료, args.제출서)
            print("검수 대기 · 판매 보류 · 접수번호", key)
            return 0
        code, detail = verify(base, item, args.원문)
        print("일치" if code == 0 else "판매 보류", "·", detail)
        return code
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        print("판매 보류 ·", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
