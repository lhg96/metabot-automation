#!/usr/bin/env python3
"""화면 테스트용 가상 대사체 데이터 생성기.

30행짜리 mock_metabolomics_data.csv 생성
(컬럼: Metabolite_Name, log2_Fold_Change, p_value)

실행:
    python generate_mock_data.py [출력경로.csv]
"""
import csv
import random
import sys
from pathlib import Path

random.seed(42)  # 재현 가능한 고정 시드

# 대사체 이름 (HMDB 스타일)
BASE_NAMES = [
    "Glucose", "Lactate", "Pyruvate", "Citrate", "Succinate", "Fumarate",
    "Malate", "Oxaloacetate", "Alanine", "Glutamate", "Glutamine", "Serine",
    "Glycine", "Threonine", "Valine", "Leucine", "Isoleucine", "Lysine",
    "Arginine", "Histidine", "Phenylalanine", "Tyrosine", "Tryptophan",
    "Methionine", "Proline", "Aspartate", "Asparagine", "Cysteine",
    "Creatinine", "Urea",
]

assert len(BASE_NAMES) == 30, "대사체 이름 30개 필요"


def generate_rows() -> list:
    rows = []
    for i, name in enumerate(BASE_NAMES):
        # Up / Down / Non-significant 섞기 (볼케이노 플롯이 보기 좋게)
        roll = random.random()
        if roll < 0.30:  # Up-regulated: log2FC > 1, 유의
            log2fc = round(random.uniform(1.2, 4.5), 3)
            p = round(10 ** random.uniform(-8, -1.4), 8)  # 0.05 미만
        elif roll < 0.55:  # Down-regulated: log2FC < -1, 유의
            log2fc = round(random.uniform(-4.5, -1.2), 3)
            p = round(10 ** random.uniform(-8, -1.4), 8)
        else:  # Non-significant
            log2fc = round(random.uniform(-0.9, 0.9), 3)
            p = round(random.uniform(0.05, 0.9), 4)
        # 가끔 log2FC 큰데 p 큰 경우도 섞어서 경계 조건 표현
        if roll < 0.60 and random.random() < 0.15:
            log2fc = round(random.uniform(1.0, 2.5), 3)
            p = round(random.uniform(0.06, 0.4), 4)
        rows.append({"Metabolite_Name": name, "log2_Fold_Change": log2fc, "p_value": p})
    return rows


def main() -> None:
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("mock_metabolomics_data.csv")
    rows = generate_rows()

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["Metabolite_Name", "log2_Fold_Change", "p_value"])
        writer.writeheader()
        writer.writerows(rows)

    n_up = sum(1 for r in rows if r["p_value"] < 0.05 and r["log2_Fold_Change"] > 1)
    n_down = sum(1 for r in rows if r["p_value"] < 0.05 and r["log2_Fold_Change"] < -1)
    print(f"✅ 생성 완료: {out_path} ({len(rows)}행)")
    print(f"   Up-regulated: {n_up} / Down-regulated: {n_down} / Non-significant: {len(rows) - n_up - n_down}")


if __name__ == "__main__":
    main()
