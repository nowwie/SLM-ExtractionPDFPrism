import json
import logging
import os
import urllib.request
from typing import List, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# Konfigurasi Provider LLM (Default: Gemini API, Fallback: Groq API)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen2.5:1.5b")



# SKEMA OUTPUT TERSTRUKTUR (PYDANTIC)


class ItemMatchDecision(BaseModel):
    pair_index: int = Field(..., description="Indeks pasangan item dari input batch")
    is_match: bool = Field(..., description="True jika merujuk pada lingkup pekerjaan/material yang sama")
    alasan_teknis: str = Field(..., description="Penjelasan singkat perbandingan spesifikasi, satuan, dan konteks WBS")


class BatchItemMatchResponse(BaseModel):
    decisions: List[ItemMatchDecision]


class ItemNegotiationPoint(BaseModel):
    kode_item: Optional[str] = None
    nama_item: str
    harga_satuan_oe: float
    harga_satuan_vendor: float
    selisih_total_nominal: float
    analisis_deviasi: str = Field(..., description="Dugaan penyebab selisih harga atau ketidakwajaran komponen biaya")
    poin_negosiasi: str = Field(..., description="Argumen negosiasi konkret yang dapat disampaikan panitia ke vendor")


class NegotiationAdviceResponse(BaseModel):
    ringkasan_eksekutif: str = Field(..., description="Ringkasan posisi penawaran vendor terhadap OE dan daya saing HEA")
    analisis_deviasi_utama: List[str] = Field(..., description="Temuan utama deviasi biaya, ketimpangan material/jasa, atau volume")
    strategi_negosiasi_per_item: List[ItemNegotiationPoint] = Field(..., description="Poin negosiasi untuk item prioritas Pareto")
    risiko_kontrak_dan_klarifikasi: List[str] = Field(..., description="Daftar item belum terpasang, beda qty, atau dokumen yang wajib diklarifikasi")


# =========================================================
# KLIEN LLM (GEMINI SDK + FALLBACK GROQ REST)
# =========================================================

def _call_structured_llm(system_prompt: str, user_payload: dict, schema_cls: type[BaseModel]) -> dict:
    """Memanggil LLM dengan jaminan output JSON sesuai skema Pydantic."""
    prompt_text = json.dumps(user_payload, ensure_ascii=False)

    # Jalur 1: Google Gemini API (google-genai)
    if LLM_PROVIDER == "gemini" and GEMINI_API_KEY:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt_text,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                response_schema=schema_cls,
                temperature=0.1,
            ),
        )
        return json.loads(response.text)

    # Jalur 2: Groq API (OpenAI-compatible JSON mode, tanpa dependency tambahan)
    if GROQ_API_KEY:
        schema_hint = json.dumps(schema_cls.model_json_schema(), ensure_ascii=False)
        req_body = {
            "model": GROQ_MODEL,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": f"{system_prompt}\n\nKembalikan JSON valid sesuai JSON Schema berikut:\n{schema_hint}",
                },
                {"role": "user", "content": prompt_text},
            ],
        }
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=json.dumps(req_body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            content = raw["choices"][0]["message"]["content"]
            return json.loads(content)

    raise RuntimeError(
        "API Key LLM belum dikonfigurasi. Set environment variable GEMINI_API_KEY atau GROQ_API_KEY."
    )


# 1. BATCH RESOLVER UNTUK ITEM AMBIGU (OE <-> VENDOR)

RESOLVER_SYSTEM_PROMPT = """
Anda adalah Senior Procurement & Quantity Surveyor Engineer di sektor energi dan konstruksi.
Tugas Anda mengevaluasi daftar pasangan kandidat item antara Owner Estimate (OE) dan Penawaran Vendor yang memiliki kemiripan teks menengah (0.65 - 0.88).

Aturan Evaluasi:
1. Bandingkan nama_item, spesifikasi/rincian_lingkup, satuan, dan konteks hierarki WBS (bab, sub_bab, kelompok_pekerjaan).
2. Tetapkan `is_match = true` HANYA jika kedua item merujuk pada objek pekerjaan atau material yang setara secara teknis (meski beda singkatan, urutan kata, atau konversi satuan wajar seperti 'bh' vs 'ea').
3. Tetapkan `is_match = false` jika spesifikasi kapasitas/ukuran berbeda (mis. kabel 2x1.5mm vs 4x2.5mm, pipa 2 inch vs 4 inch), beda zona/tangki secara eksplisit, atau berbeda jenis pekerjaan.
4. Evaluasi setiap `pair_index` secara objektif dan berikan `alasan_teknis` maksimal 1 kalimat padat dalam Bahasa Indonesia.
""".strip()


def resolve_ambiguous_items_batch(ambiguous_pairs: list[dict]) -> dict[int, dict]:
    """
    Memproses seluruh item ambigu milik satu vendor dalam 1 kali batch call ke LLM.
    Mengembalikan mapping {pair_index: {"is_match": bool, "alasan_teknis": str}}.
    """
    if not ambiguous_pairs:
        return {}

    compact_batch = []
    for idx, pair in enumerate(ambiguous_pairs):
        oe = pair.get("oe_item") or {}
        v = pair.get("vendor_item") or {}
        compact_batch.append({
            "pair_index": idx,
            "similarity_score": pair.get("confidence"),
            "oe": {
                "kode": oe.get("kode_item"),
                "nama": oe.get("nama_item"),
                "satuan": oe.get("satuan"),
                "hierarki": oe.get("hierarki"),
                "rincian": [r.get("deskripsi") for r in (oe.get("rincian_lingkup") or [])[:3]],
            },
            "vendor": {
                "kode": v.get("kode_item"),
                "nama": v.get("nama_item"),
                "satuan": v.get("satuan"),
                "hierarki": v.get("hierarki"),
                "rincian": [r.get("deskripsi") for r in (v.get("rincian_lingkup") or [])[:3]],
            },
        })

    parsed = _call_structured_llm(
        system_prompt=RESOLVER_SYSTEM_PROMPT,
        user_payload={"kandidat_pasangan": compact_batch},
        schema_cls=BatchItemMatchResponse,
    )

    decisions_map = {}
    for d in parsed.get("decisions", []):
        decisions_map[int(d["pair_index"])] = {
            "is_match": bool(d["is_match"]),
            "alasan_teknis": d["alasan_teknis"],
        }
    return decisions_map


def apply_llm_item_resolution(vendor_eval: dict) -> dict:
    """
    Menjalankan batch resolver pada `item_ambigu_perlu_llm` milik satu vendor,
    lalu memperbarui `detail_komparasi_item`, `kualitas_penawaran`, dan `top_target_negosiasi`.
    """
    ambiguous_list = vendor_eval.get("item_ambigu_perlu_llm") or []
    if not ambiguous_list:
        return vendor_eval

    try:
        decisions = resolve_ambiguous_items_batch(ambiguous_list)
    except Exception as e:
        logger.warning("LLM batch resolver dilewati karena error: %s", e)
        vendor_eval["llm_resolution_status"] = f"skipped: {type(e).__name__}"
        return vendor_eval

    # Petakan keputusan berdasarkan indeks kemunculan item berstatus 'needs_llm_review'
    updated_comparisons = []
    review_cursor = 0
    confirmed_count = 0
    rejected_count = 0

    for comp in vendor_eval.get("detail_komparasi_item") or []:
        if comp.get("match_status") != "needs_llm_review":
            updated_comparisons.append(comp)
            continue

        decision = decisions.get(review_cursor)
        review_cursor += 1

        if decision is None:
            updated_comparisons.append(comp)
        elif decision["is_match"]:
            comp["match_status"] = "matched_by_llm"
            comp["llm_alasan_teknis"] = decision["alasan_teknis"]
            updated_comparisons.append(comp)
            confirmed_count += 1
        else:
            rejected_count += 1

    # Hitung ulang metrik kualitas & top 10 target negosiasi secara deterministik
    qual = vendor_eval["kualitas_penawaran"]
    qual["item_matched"] += confirmed_count
    qual["item_perlu_review_llm"] = max(0, qual["item_perlu_review_llm"] - (confirmed_count + rejected_count))
    qual["item_oe_tidak_ada"] += rejected_count
    qual["item_tambahan_vendor"] += rejected_count
    qual["jumlah_harga_timpang"] = sum(1 for x in updated_comparisons if x.get("is_harga_timpang"))
    qual["jumlah_deviasi_qty"] = sum(1 for x in updated_comparisons if x.get("deviasi_qty"))

    vendor_eval["detail_komparasi_item"] = updated_comparisons
    vendor_eval["top_target_negosiasi"] = sorted(
        [x for x in updated_comparisons if (x.get("selisih_total_nominal") or 0.0) > 0],
        key=lambda x: x["selisih_total_nominal"],
        reverse=True,
    )[:10]
    vendor_eval["llm_resolution_status"] = "resolved"
    return vendor_eval


# 2. GENERATOR NARASI DEVIASI & STRATEGI NEGOSIASI

ADVISOR_SYSTEM_PROMPT = """
Anda adalah Lead Procurement Strategist yang menyusun memo evaluasi teknis-komersial dan panduan negosiasi bagi panitia pengadaan.

Aturan Ketat:
1. GUNAKAN HANYA angka yang diberikan pada input JSON. DILARANG menghitung ulang, mengubah, atau mengarang angka baru.
2. Pada `strategi_negosiasi_per_item`, salin nilai `harga_satuan_oe`, `harga_satuan_vendor`, dan `selisih_total_nominal` persis seperti pada input.
3. Berikan analisis yang tajam, praktis, dan langsung pada inti negosiasi (mis. menyoroti item berbiaya dominan/Pareto, item harga timpang >110% OE, ketidaksesuaian volume/qty, atau item OE yang tidak tercantum di penawaran vendor).
4. Gunakan Bahasa Indonesia profesional dan lugas.
""".strip()


def generate_negotiation_advice(vendor_eval: dict, peringkat_info: Optional[dict] = None) -> dict:
    """
    Menghasilkan analisis deviasi dan strategi negosiasi terstruktur untuk satu vendor
    berdasarkan hasil kalkulasi deterministik dari `evaluation_engine.py`.
    """
    timpang_items = [
        x for x in (vendor_eval.get("detail_komparasi_item") or [])
        if x.get("is_harga_timpang")
    ][:10]

    qty_mismatch_items = [
        {
            "kode_item": x.get("kode_item"),
            "nama_item": x.get("nama_item"),
            "qty_oe": x.get("qty_oe"),
            "qty_vendor": x.get("qty_vendor"),
        }
        for x in (vendor_eval.get("detail_komparasi_item") or [])
        if x.get("deviasi_qty")
    ][:10]

    payload = {
        "vendor_nama": vendor_eval.get("vendor_nama"),
        "posisi_peringkat": peringkat_info,
        "ringkasan_finansial": vendor_eval.get("ringkasan_finansial"),
        "tkdn_dan_hea": vendor_eval.get("tkdn_dan_hea"),
        "kualitas_penawaran": vendor_eval.get("kualitas_penawaran"),
        "top_target_negosiasi_pareto": vendor_eval.get("top_target_negosiasi") or [],
        "sampel_harga_timpang": timpang_items,
        "sampel_deviasi_qty": qty_mismatch_items,
    }

    try:
        return _call_structured_llm(
            system_prompt=ADVISOR_SYSTEM_PROMPT,
            user_payload=payload,
            schema_cls=NegotiationAdviceResponse,
        )
    except Exception as e:
        logger.warning("Generator narasi negosiasi dilewati karena error: %s", e)
        return {
            "status": "skipped",
            "reason": f"{type(e).__name__}: {e}",
        }