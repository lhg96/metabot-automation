"""KOREAN_ENTITY_MAPPER tool: converts Korean biological/metabolomics terms into standard
ontology terms (English labels + ChEBI/HMDB/Wikidata IDs) used for knowledge-graph entity
resolution.

Strategy (two layers, as requested):
  1. Dictionary layer: curated ko -> en/ontology mapping for common metabolomics terms.
  2. Embedding/search fallback: Wikidata search API (free) with language=ko returns the
     closest entities; their English labels and QIDs are used as the mapping.
"""
import json
from typing import List, Type

import requests
from langchain.tools import BaseTool
from pydantic import BaseModel, Field

from app.core.session import setup_logger

logger = setup_logger(__name__)

WIKIDATA_SEARCH = "https://www.wikidata.org/w/api.php"
HEADERS = {"User-Agent": "MetaboT-Automation/1.0 (metabolomics demo; contact: local)"}

# ---------------------------------------------------------------------------
# Layer 1: curated Korean -> English/ontology dictionary
# ---------------------------------------------------------------------------
KO_DICT = {
    # --- clinical/serum metabolomics ---
    "혈청": ("serum", None, None, "Q488104"),
    "포도당": ("glucose", "CHEBI:17634", "HMDB0000122", "Q924289"),
    "콜레스테롤": ("cholesterol", "CHEBI:16113", "HMDB0000067", "Q43656"),
    "크레아티닌": ("creatinine", "CHEBI:16737", "HMDB0000562", "Q408646"),
    "요소": ("urea", "CHEBI:16199", "HMDB0000294", "Q48318"),
    "젖산": ("lactic acid", "CHEBI:422", "HMDB0000190", "Q409129"),
    "피루브산": ("pyruvic acid", "CHEBI:32816", "HMDB0000243", "Q135299"),
    "시트르산": ("citric acid", "CHEBI:30769", "HMDB0000094", "Q159683"),
    "아미노산": ("amino acid", None, None, "Q8066"),
    "지방산": ("fatty acid", None, None, "Q61476"),
    "글루탐산": ("glutamic acid", "CHEBI:18211", "HMDB0000148", "Q178160"),
    "글루타민": ("glutamine", "CHEBI:18050", "HMDB0000641", "Q181619"),
    "알라닌": ("alanine", "CHEBI:16977", "HMDB0000161", "Q218642"),
    "류신": ("leucine", "CHEBI:15603", "HMDB0000687", "Q61821660"),
    "발린": ("valine", "CHEBI:16414", "HMDB0000883", "Q178527"),
    "이소류신": ("isoleucine", "CHEBI:17191", "HMDB0000172", "Q484940"),
    "트레오닌": ("threonine", "CHEBI:16857", "HMDB0000167", "Q186529"),
    "메티오닌": ("methionine", "CHEBI:16811", "HMDB0000696", "Q180421"),
    "리신": ("lysine", "CHEBI:18019", "HMDB0000182", "Q178436"),
    "아르기닌": ("arginine", "CHEBI:29016", "HMDB0000517", "Q173739"),
    "히스티딘": ("histidine", "CHEBI:27570", "HMDB0000177", "Q485710"),
    "페닐알라닌": ("phenylalanine", "CHEBI:17295", "HMDB0000159", "Q167345"),
    "티로신": ("tyrosine", "CHEBI:18186", "HMDB0000158", "Q188779"),
    "트립토판": ("tryptophan", "CHEBI:16828", "HMDB0000929", "Q82803"),
    "프롤린": ("proline", "CHEBI:26271", "HMDB0000162", "Q484940"),
    "세린": ("serine", "CHEBI:17822", "HMDB0000187", "Q183290"),
    "시스테인": ("cysteine", "CHEBI:15356", "HMDB0000574", "Q186474"),
    "아스파르트산": ("aspartic acid", "CHEBI:22660", "HMDB0000191", "Q185880"),
    "글리신": ("glycine", "CHEBI:15428", "HMDB0000123", "Q620730"),
    # --- natural product / plant metabolomics ---
    "알칼로이드": ("alkaloid", None, None, "Q93280"),
    "테르페노이드": ("terpenoid", None, None, "Q426694"),
    "플라보노이드": ("flavonoid", None, None, "Q188737"),
    "폴리페놀": ("polyphenol", None, None, "Q415932"),
    "사포닌": ("saponin", None, None, "Q412425"),
    "탄닌": ("tannin", None, None, "Q186474"),
    "리그난": ("lignan", None, None, "Q278512"),
    "쿠마린": ("coumarin", "CHEBI:23403", None, "Q410893"),
    "퀴논": ("quinone", None, None, "Q406420"),
    "스테로이드": ("steroid", None, None, "Q177911"),
    "스테롤": ("sterol", None, None, "Q418589"),
    "지질": ("lipid", None, None, "Q11371"),
    "당류": ("saccharide", None, None, "Q417913"),
    "유기산": ("organic acid", None, None, "Q418326"),
    "대사체": ("metabolite", None, None, "Q407595"),
    "대사체학": ("metabolomics", None, None, "Q471545"),
    "질량분석": ("mass spectrometry", None, None, "Q180809"),
    "액체크로마토그래피": ("liquid chromatography", None, None, "Q629027"),
    "추출물": ("extract", None, None, "Q101981"),
    "식물": ("plant", None, None, "Q756"),
    "종자": ("seed", None, None, "Q40763"),
    "잎": ("leaf", None, None, "Q33971"),
    "뿌리": ("root", None, None, "Q1539368"),
    "줄기": ("stem", None, None, "Q340169"),
    "꽃": ("flower", None, None, "Q506"),
    "껍질": ("bark", None, None, "Q906364"),
    "양이온 모드": ("positive ionization mode", None, None, None),
    "음이온 모드": ("negative ionization mode", None, None, None),
    "머무름 시간": ("retention time", None, None, "Q569616"),
    "생물활성": ("bioactivity", None, None, None),
    "억제율": ("inhibition rate", None, None, None),
    "리슈마니아": ("Leishmania", None, None, "Q524818"),
    "파동편모충": ("Trypanosoma", None, None, "Q541301"),
    "항균": ("antimicrobial", None, None, None),
    "항산화": ("antioxidant", None, None, "Q133948"),
    "항염": ("anti-inflammatory", None, None, None),
    "독성": ("toxicity", None, None, "Q274160"),
    "대사체 동정": ("metabolite identification", None, None, None),
    "지식 그래프": ("knowledge graph", None, None, "Q180589"),
    "보고서": ("report", None, None, None),
    "의뢰서": ("analysis request", None, None, None),
}

# ---------------------------------------------------------------------------
# Layer 2: Wikidata search fallback (free API, language=ko)
# ---------------------------------------------------------------------------
def _wikidata_search(term: str, limit: int = 3) -> List[dict]:
    try:
        resp = requests.get(
            WIKIDATA_SEARCH,
            params={
                "action": "wbsearchentities",
                "search": term,
                "language": "ko",
                "uselang": "en",
                "format": "json",
                "limit": limit,
                "type": "item",
            },
            headers=HEADERS,
            timeout=15,
        )
        resp.raise_for_status()
        out = []
        for hit in resp.json().get("search", []):
            out.append(
                {
                    "ko_label": hit.get("label", ""),
                    "en_label": hit.get("description", ""),
                    "wikidata_id": hit.get("id"),
                    "source": "wikidata-search",
                }
            )
        return out
    except Exception as exc:
        logger.warning(f"Wikidata search failed for '{term}': {exc}")
        return []


class KoreanEntityMapperInput(BaseModel):
    korean_terms: List[str] = Field(
        description="List of Korean biological/metabolomics terms to map (e.g. ['혈청', '포도당'])."
    )


class KoreanEntityMapper(BaseTool):
    name: str = "KOREAN_ENTITY_MAPPER"
    description: str = (
        "Maps Korean biological/metabolomics terms (e.g. 혈청, 포도당, 알칼로이드) to standard "
        "ontology terms: English label + ChEBI/HMDB IDs and Wikidata QID. Call this FIRST "
        "whenever the user question contains Korean biological keywords, then use the returned "
        "English/ontology terms with the other entity-resolution tools."
    )
    args_schema: Type[BaseModel] = KoreanEntityMapperInput

    def _run(self, korean_terms: List[str]) -> str:
        results = []
        for term in korean_terms:
            term = term.strip()
            if not term:
                continue
            if term in KO_DICT:
                en, chebi, hmdb, qid = KO_DICT[term]
                results.append(
                    {
                        "ko_term": term,
                        "en_term": en,
                        "chebi_id": chebi,
                        "hmdb_id": hmdb,
                        "wikidata_id": qid,
                        "source": "dictionary",
                    }
                )
            else:
                hits = _wikidata_search(term)
                if hits:
                    results.append(
                        {
                            "ko_term": term,
                            "en_term": hits[0]["en_label"],
                            "chebi_id": None,
                            "hmdb_id": None,
                            "wikidata_id": hits[0]["wikidata_id"],
                            "source": "wikidata-search",
                            "candidates": hits,
                        }
                    )
                else:
                    results.append(
                        {
                            "ko_term": term,
                            "en_term": None,
                            "chebi_id": None,
                            "hmdb_id": None,
                            "wikidata_id": None,
                            "source": "unmapped",
                        }
                    )
        return json.dumps(results, ensure_ascii=False, indent=2)
