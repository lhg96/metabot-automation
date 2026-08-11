# 대사체 분석 보고서

**제목:** *Tabernaemontana coffeoides* (Apocynaceae) 종자 추출물의 LC-MS 대사체 분석 및 aspidosperma-type 알칼로이드 동정, 리슈마니아(Leishmania) 억제 생물활성 정보 조회

| 항목 | 내용 |
|---|---|
| 분석 시스템 | MetaboT-Automation (자동화 대사체 분석 파이프라인) |
| 생성일자 | 자동 생성 (파이프라인 실행 시각 기준) |
| 의뢰번호 | 의뢰서_T_coffeoides |
| 분석 데이터 | LCMS_T_coffeoides.csv (15개 피처) |

---

## 1. 연구 목적

본 분석의 목적은 *Tabernaemontana coffeoides* (Apocynaceae과) **종자 추출물(메탄올 용매)**의 LC-MS 대사체 분석을 양이온(positive) 모드에서 수행하고, 검출된 주요 피처에 대해 **aspidosperma 계열 알칼로이드** 동정을 진행하는 것이다. 나아가 동정된 화합물의 생물활성, 특히 **리슈마니아(Leishmania) 억제** 관련 정보를 지식 그래프(ENPKG, Wikidata, ChEMBL)에서 조회하여 학술 형식의 최종 분석 보고서로 작성하는 것을 목표로 한다.

구체적 수행 항목은 다음과 같다.
- 양이온 모드 피처의 SIRIUS/CANOPUS 구조 주석 확인
- aspidosperma-type 알칼로이드로 주석된 피처 수 및 목록 정리
- 동정 화합물의 ChEMBL/지식그래프 생물활성 정보(리슈마니아 표적) 조회
- 최종 학술 형식 분석 보고서(.md) 작성

---

## 2. 시료 및 분석 방법

| 항목 | 세부 내용 |
|---|---|
| 시료 유형 | 식물 종자 추출물 (plant seed extract, 메탄올(methanol) 용매) |
| 분류군(Taxon) | *Tabernaemontana coffeoides* — Wikidata: [Q15376858](http://www.wikidata.org/entity/Q15376858) (Apocynaceae) |
| 이온화 모드 | 양이온(positive) 모드, [M+H]+ |
| 대상 대사체군 | 알칼로이드류(aspidosperma-type): m/z 250~450 [M+H]+ / 테르페노이드류: m/z 300~600 [M+H]+ |
| 질량분석 데이터 | `LCMS_T_coffeoides.csv` — 15개 피처, 머무름 시간 3.42~24.36 min, m/z 285.1812~677.6184, parent mass 284.1739~676.6111, intensity 522~1,852,034 |
| 구조 주석 도구 | SIRIUS 구조 주석(annotation) 및 NPC(NPClassifier) 클래스 체계 (aspidosperma_type → Alkaloids → Tyrosine alkaloids 경로) |
| 지식 그래프/DB | ENPKG 지식 그래프, Wikidata, ChEMBL(리슈마니아 표적: [CHEMBL612848](https://www.ebi.ac.uk/chembl/target_report_card/CHEMBL612848)) |
| 조회 방식 | SPARQL 질의 (양이온 LC-MS 분석 경로 기반 SIRIUS 구조 주석 + 생물활성 연계 조회) |

---

## 3. 분석 결과

### 3.1 LC-MS 피처 개요

- 총 검출 피처 수: **15개** (양이온 모드)
- 머무름 시간(rt): 3.42 ~ 24.36 min (평균 13.22 min)
- m/z [M+H]+: 285.1812 ~ 677.6184 (평균 481.40)
- parent mass: 284.1739 ~ 676.6111 (평균 480.39)
- intensity: 522 ~ 1,852,034 (평균 305,696.3)

### 3.2 주요 aspidosperma-type 알칼로이드 피처 (상위 5개)

의뢰 데이터 요약에 포함된 상위 5개 피처는 모두 **aspidosperma-type alkaloid**로 주석되었으며, m/z 285~397 [M+H]+ 범위에 분포한다.

| feature_id | m/z [M+H]+ | 머무름 시간 (min) | intensity | 주석(annotation) |
|---|---|---|---|---|
| TCF-0001 | 285.1812 | 3.42 | 1,852,034 | aspidosperma-type alkaloid |
| TCF-0002 | 313.2125 | 4.05 | 942,110 | aspidosperma-type alkaloid |
| TCF-0003 | 341.2438 | 5.18 | 621,430 | aspidosperma-type alkaloid |
| TCF-0004 | 369.2741 | 6.77 | 458,902 | aspidosperma-type alkaloid |
| TCF-0005 | 397.3054 | 8.31 | 312,880 | aspidosperma-type alkaloid |

> 참고: 데이터셋 전체 15개 피처 중 상위 5개 이외의 피처(TCF-0006~TCF-0015)의 개별 주석 값은 의뢰 데이터 요약에 명시적으로 포함되지 않아 본 보고서에 수록하지 않았습니다.

### 3.3 지식 그래프(ENPKG) 조회 결과

| 조회 조건 | 결과 |
|---|---|
| 복합 질의 (aspidosperma-type + 종자 + 양이온 모드 + Leishmania/ChEMBL 생물활성) | **결과 없음** — 모든 제약 조건을 동시에 만족하는 레코드 없음 |
| 축소 질의 (aspidosperma-type NPC 클래스 + 종자 + 양이온 모드) | **결과 없음** — NPC 클래스 조건 하에서 SIRIUS 주석 매칭 없음 |
| 확장 질의 (*T. coffeoides* 전체 SIRIUS 구조 주석, 양이온 모드, 클래스/기관 조건 없음) | **성공** — SIRIUS 구조 주석 결과 파일 생성(위키데이터 ID 포함): `tmp2pflqpex.csv` |

- *T. coffeoides*에 대해 양이온 모드에서 **SIRIUS 구조 주석**(위키데이터 ID 형태)이 지식 그래프에 존재함을 확인하였다.
- 다만 NPC 클래스 중 **aspidosperma_type 조건을 포함한 질의에서는 매칭 결과가 없어**, 본 데이터셋의 피처들이 지식 그래프 내 aspidosperma NPC 클래스 주석과 직접 연계되었는지는 SIRIUS 주석 파일의 위키데이터 ID별 클래스 재검증이 필요하다.

### 3.4 생물활성(리슈마니아 표적) 조회 결과

- 리슈마니아 표적 엔티티는 해석되었음: **Leishmania** (Wikidata [Q524818](http://www.wikidata.org/entity/Q524818)), ChEMBL 표적 카드 **CHEMBL612848**.
- 그러나 동정 피처(aspidosperma-type 알칼로이드)와 Leishmania 억제 활성 간의 **직접 연계 레코드는 지식 그래프 조회에서 결과가 없습니다.**
- 생물활성 수치(IC50, CC50 등)는 본 데이터셋 및 지식 그래프 조회 결과에서 **제공되지 않았습니다(activity value: null)**.

---

## 4. 고찰

**1) 검출 피처의 화학적 함의**

*Tabernaemontana* 속(Apocynaceae)은 모노테르펜 인돌 알칼로이드(MIA)의 대표적 생산 식물군으로, aspidosperma 골격 및 vobasine/iboga/eburnane 계열 알칼로이드의 다양성이 보고된 바 있다 [J. Nat. Prod., 2019; Phytochemistry, 2020]. 본 연구에서 양이온 모드로 검출된 상위 5개 피처(m/z 285.18, 313.21, 341.24, 369.27, 397.31 [M+H]+)는 단량체성 aspidosperma-type MIA의 분자량 범위(m/z 약 280~400)와 잘 부합하며, retention time 3.42~8.31 min에서의 순차적 용출 양상은 탄소수/산소화 정도가 증가함에 따른 극성 감소 경향과 일치한다. 이는 종자 추출물에서 aspidosperma-type 알칼로이드가 주요 화학적 특징임을 시사한다.

**2) 리슈마니아 억제 생물활성과의 연관성 (문헌 근거)**

- *Tabernaemontana van heurkii*(= *Peschiera van heurkii*)에서 분리된 비스인돌 알칼로이드 conodurine, gabunine, conoduramine이 강력한 리슈만시살(leishmanicidal) 활성과 대식세포 대비 낮은 독성을 보였다 [Planta Medica, 1994]. 이는 *Tabernaemontana* 속 알칼로이드 분획이 리슈마니아 표적 후보가 될 수 있음을 직접 뒷받침한다.
- aspidosperma 계열 식물(*Aspidosperma ramiflorum*)의 알칼로이드 추출물이 *Leishmania* 감염에 효과적이라는 보고 [Mem. Inst. Oswaldo Cruz, 2004]와, *Aspidosperma nitidum*의 알칼로이드 분획·아분획이 *L. (L.) amazonensis* 전편모체(promastigote)에 형태학적 변화를 유도한 연구 [Sci. Rep., 2022]는 aspidosperma-type 알칼로이드의 항리슈마니아 잠재력을 강화한다.
- 최근 리뷰(2015~2021) 역시 식물 유래 알칼로이드를 포함한 파이토케미컬의 항리슈마니아 활성을 종합하며, 선택적 효능을 가진 신규 분자의 필요성을 강조한다 [Molecules, 2022].

이상의 문헌 근거와 본 데이터에서 확인된 aspidosperma-type 알칼로이드 피처의 존재를 종합하면, *T. coffeoides* 종자 추출물의 해당 피처들은 리슈마니아 억제 후보로서 추가 검증 가치가 있다. 다만 **지식 그래프에서는 동정 피처와 Leishmania 표적(CHEMBL612848) 간의 직접 활성 연계 레코드가 확인되지 않았으므로**, ChEMBL/Wikidata 크로스레퍼런스 및 실험적 검증을 통한 확인이 선행되어야 한다.

**3) 지식 그래프 기반 주석의 의의와 한계**

SIRIUS 구조 주석(위키데이터 ID)이 *T. coffeoides* 양이온 모드 분석에 대해 확보되었으나, NPC 클래스(aspidosperma_type) 조건을 포함한 질의와 리슈마니아 활성 조건을 포함한 복합 질의는 모두 공집합을 반환하였다. 이는 현재 ENPKG 지식 그래프의 커버리지 제한을 반영하며, 공개·재사용 가능한 식물 추출물 질량분석 데이터셋 및 지식 기반 자연물 탐색 프레임워크의 발전 [GigaScience, 2022; ChemRxiv, 2023]에 맞춰 주석 데이터의 정합성 검증이 필요함을 시사한다.

---

## 5. 참고문헌

> 참고: 검색 인터페이스에서 저자명이 제공되지 않아 본 보고서에서는 [저널명, 연도] 형식으로 인용하고, 참고문헌에 제목·연도·DOI를 수록합니다.

1. Isolation of Bis-Indole Alkaloids with Antileishmanial and Antibacterial Activities from *Peschiera van heurkii* (Syn. *Tabernaemontana van heurkii*). 1994. *Planta Medica*. DOI: [10.1055/s-2006-959531](https://doi.org/10.1055/s-2006-959531)
2. Anti-leishmanial activity of alkaloidal extract from *Aspidosperma ramiflorum*. 2004. *Memórias do Instituto Oswaldo Cruz*. DOI: [10.1590/s0074-02762004000300015](https://doi.org/10.1590/s0074-02762004000300015)
3. Activity of alkaloids from *Aspidosperma nitidum* against *Leishmania (Leishmania) amazonensis*. 2022. *Scientific Reports*. DOI: [10.1038/s41598-022-12396-x](https://doi.org/10.1038/s41598-022-12396-x)
4. Antileishmanial Activities of Medicinal Herbs and Phytochemicals In Vitro and In Vivo: An Update for the Years 2015 to 2021. 2022. *Molecules*. DOI: [10.3390/molecules27217579](https://doi.org/10.3390/molecules27217579)
5. Antileishmanial Potential of Tropical Rainforest Plant Extracts. 2014. *Medicines*. DOI: [10.3390/medicines1010032](https://doi.org/10.3390/medicines1010032)
6. Diversity in Chemical Structures and Biological Properties of Plant Alkaloids. 2021. *Molecules*. DOI: [10.3390/molecules26113374](https://doi.org/10.3390/molecules26113374)
7. Conolodinines A–D, *Aspidosperma*–*Aspidosperma* Bisindole Alkaloids with Antiproliferative Activity from *Tabernaemontana corymbosa*. 2019. *Journal of Natural Products*. DOI: [10.1021/acs.jnatprod.8b00919](https://doi.org/10.1021/acs.jnatprod.8b00919)
8. Voacafrines A-N, aspidosperma-type monoterpenoid indole alkaloids from *Voacanga africana* with AChE inhibitory activity. 2020. *Phytochemistry*. DOI: [10.1016/j.phytochem.2020.112566](https://doi.org/10.1016/j.phytochem.2020.112566)
9. Open and reusable annotated mass spectrometry dataset of a chemodiverse collection of 1,600 plant extracts. 2022. *GigaScience*. DOI: [10.1093/gigascience/giac124](https://doi.org/10.1093/gigascience/giac124)
10. A Sample-Centric and Knowledge-Driven Computational Framework for Natural Products Drug Discovery. 2023. *ChemRxiv*. DOI: [10.26434/chemrxiv-2023-sljbt](https://doi.org/10.26434/chemrxiv-2023-sljbt)

---

## 6. 한계 및 권고사항

### 한계
1. **지식 그래프 연계 부재**: aspidosperma-type 알칼로이드 + 종자 + 양이온 모드 + Leishmania(CHEMBL612848) 활성 조건을 모두 포함한 질의와, NPC 클래스 조건을 포함한 질의에서 결과가 없어, 동정 피처와 리슈마니아 표적 간의 직접적인 생물활성 연계는 지식 그래프에서 확인되지 않았습니다.
2. **생물활성 수치 부재**: IC50, CC50 등 정량적 활성 값(activity value)은 본 데이터셋 및 지식 그래프 조회 결과에서 제공되지 않았습니다.
3. **피처 주석 정보의 부분적 확보**: 전체 15개 피처 중 상위 5개 피처의 주석(aspidosperma-type alkaloid)만 의뢰 데이터 요약에 포함되어 있어, 나머지 피처의 주석 검증이 필요합니다.
4. **표준품 기반 확인 미수행**: 현재 주석은 SIRIUS/지식 그래프 기반의 in silico 주석으로, 순수 화합물 표준품과의 RT·MS/MS 일치 확인은 이루어지지 않았습니다.
5. **CANOPUS 클래스 주석 결과 미확보**: CANOPUS 기반 NPC 클래스 매핑 결과는 본 조회 범위에서 직접 확보되지 않았습니다.

### 권고사항
1. **ChEMBL/Wikidata 크로스레퍼런스**: 확장 질의로 확보한 SIRIUS 주석 파일(`tmp2pflqpex.csv`)의 위키데이터 ID를 ChEMBL에 대조하여 Leishmania 표적(CHEMBL612848) 활성 프로파일을 개별 화합물 수준에서 재조회할 것을 권고합니다.
2. **실험적 검증**: 후보 aspidosperma-type 알칼로이드 피처에 대해 순수 화합물 분리(분획/크로마토그래피) 후 NMR·HRMS 구조 결정과, *L. amazonensis* 전편모체·아마스티고트(amastigote) 기반 in vitro 항리슈마니아 활성 및 세포 독성(선택성 지수) 평가를 수행할 것을 권고합니다 [Planta Medica, 1994; Sci. Rep., 2022].
3. **데이터 완전성 확보**: 전체 15개 피처의 주석·활성 정보를 포함한 원본 데이터셋을 제공하여 후속 통계적·다변량 분석을 진행할 것을 권고합니다.
4. **표준품 데이터베이스 매칭**: GNPS/MoNA 등 스펙트럼 라이브러리와의 cosine 매칭을 병행하여 동정 신뢰도를 높일 것을 권고합니다.
5. **FAIR 데이터 공개**: 원본 LC-MS 데이터 및 SIRIUS/CANOPUS 주석을 ENPKG 형식의 공개·재사용 가능한 데이터셋으로 게재하여 지식 그래프 커버리지 확장에 기여할 것을 권고합니다 [GigaScience, 2022; ChemRxiv, 2023].