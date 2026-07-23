"""Demo (`python -m app.demo_lookup`): insert a base tx plus near-duplicates and a
different tx into Qdrant, then print retrieved neighbours and similarity scores.
Requires a reachable Qdrant; no Redis needed.
"""

from __future__ import annotations

import asyncio
import json

from app.core.config import settings
from app.core.embedding import cosine, embed
from app.consumers.stream_consumer import compute_result
from app.db.qdrant_client import QdrantRepo


def _tx(txid: str, device: str, merchant: str, ttype: str, amount: float) -> dict:
    return {
        "transaction_id": txid,
        "device_id": device,
        "merchant_category": merchant,
        "type": ttype,
        "amount": amount,
        "account_id": "C-demo",
    }


async def main() -> None:
    repo = QdrantRepo()
    await repo.ensure_collection()

    base = _tx("demo-base", "D-PHONE-1", "electronics", "PAYMENT", 199.99)
    near_1 = _tx("demo-near-1", "D-PHONE-1", "electronics", "PAYMENT", 200.49)
    near_2 = _tx("demo-near-2", "D-PHONE-1", "electronics", "PAYMENT", 198.75)
    different = _tx("demo-diff", "D-LAPTOP-9", "groceries", "TRANSFER", 5432.10)

    for tx in (base, near_1, near_2, different):
        vec = embed(tx, dim=settings.qdrant_vector_size)
        await repo.upsert(tx["transaction_id"], vec, {
            "transaction_id": tx["transaction_id"],
            "device_id": tx["device_id"],
            "merchant_category": tx["merchant_category"],
        })

    print("Local cosine (no Qdrant) sanity check:")
    print(f"  base vs near-1 : {cosine(embed(base), embed(near_1)):.4f}")
    print(f"  base vs near-2 : {cosine(embed(base), embed(near_2)):.4f}")
    print(f"  base vs diff   : {cosine(embed(base), embed(different)):.4f}")
    print()

    query_vec = embed(base, dim=settings.qdrant_vector_size)
    neighbors = await repo.search("demo-base", query_vec, top_k=5)
    result = compute_result(neighbors)

    print(f"Qdrant nearest neighbours for {base['transaction_id']!r}:")
    print(json.dumps(result, indent=2))
    print()
    print(f"SIMILARITY_THRESHOLD={settings.similarity_threshold} -> "
          f"flag={result['flag']} (max_similarity={result['max_similarity']})")

    await repo.close()


if __name__ == "__main__":
    asyncio.run(main())
