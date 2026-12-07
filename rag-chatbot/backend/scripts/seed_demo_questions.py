"""Fill the question log with realistic sample questions, to try the topic dashboard.

    docker compose exec backend python -m scripts.seed_demo_questions            # ~240 questions, 30 days
    docker compose exec backend python -m scripts.seed_demo_questions --count 400 --days 60

Rows are flagged is_demo=1. Remove them with:
    curl -X DELETE http://localhost:8000/admin/analytics/demo-questions

The questions are embedded with Gemini (one call per 100 questions), so GEMINI_API_KEY
must be set. Shipping delays are weighted to rise in the last week, so the
dashboard's headline insight has a trend to report.
"""

import argparse
import random
import re
import time

from sqlalchemy import select

from app.db.models import Company, UserRole
from app.db.session import SessionLocal
from app.ml.embeddings import embed_for_clustering
from app.services import analytics_service, question_log

# theme: (phrasings, weight before last week, weight in last week, answer rate, cited files)
THEMES: dict[str, tuple[list[str], float, float, float, list[str]]] = {
    "shipping_delay": (
        [
            "My order is late, it was supposed to arrive three days ago",
            "Why is my delivery delayed?",
            "The package still hasn't arrived after 10 days",
            "Shipping is taking forever, where is my parcel?",
            "Tracking hasn't updated in a week, is my order lost?",
            "Courier says delivery failed but nobody came",
            "الشحنة اتأخرت ليه؟",
            "الأوردر بتاعي متأخر بقاله أسبوع",
            "امتى الطلب هيوصل؟ اتأخر جدا",
            "المندوب مجاش والطلب لسه موصلش",
        ],
        1.0, 3.2, 0.55, ["shipping-policy.pdf", "delivery-faq.md"],
    ),
    "refund": (
        [
            "How long does a refund take?",
            "I returned the item but haven't received my refund",
            "Can I get my money back to my card instead of store credit?",
            "Refund status for order 4471?",
            "My refund was approved two weeks ago and still nothing",
            "عايز أسترجع فلوسي",
            "الفلوس لسه مرجعتش على الكارت",
        ],
        1.2, 1.0, 0.8, ["returns-policy.pdf"],
    ),
    "returns": (
        [
            "How do I return an item?",
            "Can I return an opened product?",
            "What is your return policy for electronics?",
            "Is return shipping free?",
            "I got the wrong size, how do I exchange it?",
            "ازاي أرجع منتج؟",
            "ينفع أبدل المقاس؟",
        ],
        1.1, 0.9, 0.9, ["returns-policy.pdf", "electronics-faq.txt"],
    ),
    "password": (
        [
            "I forgot my password",
            "The password reset email never arrives",
            "I can't log in to my account",
            "How do I change my password?",
            "My account is locked after too many attempts",
            "نسيت الباسورد",
            "مش عارف أدخل على الأكونت",
        ],
        0.9, 0.7, 0.95, ["account-help.md"],
    ),
    "payment": (
        [
            "My card payment failed at checkout",
            "I was charged twice for one order",
            "Do you accept cash on delivery?",
            "Why was my payment declined?",
            "Can I pay in installments?",
            "اتخصم مني مرتين",
            "الدفع بالفيزا مش راضي يتم",
        ],
        0.8, 0.8, 0.7, ["payments-faq.md"],
    ),
    "damaged": (
        [
            "The item arrived broken",
            "My order came damaged, what should I do?",
            "The box was crushed and the product is scratched",
            "Received a defective product",
            "المنتج وصل مكسور",
        ],
        0.6, 0.6, 0.75, ["returns-policy.pdf", "warranty-terms.pdf"],
    ),
    "cancel_change": (
        [
            "How do I cancel my order?",
            "Can I change the delivery address after ordering?",
            "I want to add an item to an order I already placed",
            "Cancel order before it ships",
            "عايز ألغي الأوردر",
            "ممكن أغير العنوان؟",
        ],
        0.7, 0.6, 0.85, ["orders-faq.md"],
    ),
    "human_agent": (
        [
            "I want to talk to a real person",
            "How do I contact customer service by phone?",
            "Is there a live chat with an agent?",
            "Connect me to a human please",
            "عايز أكلم حد من خدمة العملاء",
        ],
        0.5, 0.5, 0.3, [],
    ),
}

DAY = 86_400
# Gemini's free tier allows 100 embedded texts per minute; each text in a batch counts.
BATCH = 80


def _embed_with_retry(texts: list[str], attempts: int = 4):
    for attempt in range(attempts):
        try:
            return embed_for_clustering(texts)
        except Exception as exc:
            message = str(exc)
            if "PerDay" in message:
                raise SystemExit(
                    "Gemini's daily embedding quota is used up (free tier: 1,000 per day). "
                    "Nothing was saved; run this again after the quota resets."
                ) from exc
            if "429" not in message and "RESOURCE_EXHAUSTED" not in message or attempt == attempts - 1:
                raise
            match = re.search(r"retry in (\d+(?:\.\d+)?)s", message, re.IGNORECASE)
            delay = float(match.group(1)) + 2 if match else 62.0
            print(f"  Gemini rate limit; waiting {delay:.0f}s…")
            time.sleep(delay)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--company-slug", required=True, help="slug of the company in PostgreSQL to seed")
    parser.add_argument("--count", type=int, default=240, help="number of questions (default 240)")
    parser.add_argument("--days", type=int, default=30, help="spread them over the last N days (default 30)")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    slug = args.company_slug.strip().lower()
    with SessionLocal() as db:
        company = db.execute(select(Company).where(Company.slug == slug)).scalar_one_or_none()
        if company is None:
            available = list(db.execute(select(Company.slug).order_by(Company.slug)).scalars())
            raise SystemExit(
                f"Company slug '{slug}' was not found. Available companies: {available or '(none)'}"
            )
        company_id = company.id
        company_name = company.name

    rng = random.Random(args.seed)
    now = time.time()
    week_ago = now - 7 * DAY

    rows = []
    for _ in range(args.count):
        asked_at = now - rng.random() ** 0.8 * args.days * DAY  # a little busier recently
        recent = asked_at >= week_ago
        names = list(THEMES)
        weights = [THEMES[name][2 if recent else 1] for name in names]
        phrasings, _, _, answer_rate, files = THEMES[rng.choices(names, weights)[0]]
        answered = bool(files) and rng.random() < answer_rate
        rows.append(
            {
                "question": rng.choice(phrasings),
                "asked_at": asked_at,
                "sources": rng.sample(files, k=min(len(files), rng.randint(1, 2))) if answered else [],
                "response_ms": rng.lognormvariate(7.2, 0.35),  # ~1.3 s typical
            }
        )

    print(f"Embedding {len(rows)} questions for '{company_name}' ({slug}) with Gemini…")
    vectors = []
    for start in range(0, len(rows), BATCH):
        vectors.extend(_embed_with_retry([r["question"] for r in rows[start : start + BATCH]]))
        print(f"  {len(vectors)}/{len(rows)}")

    for row, vector in zip(rows, vectors):
        question_log.record_question(
            row["question"],
            company_id=company_id,
            sources=row["sources"],
            response_ms=row["response_ms"],
            asked_at=row["asked_at"],
            is_demo=True,
            embedding=vector,
            actor_role=UserRole.ADMIN,
        )
    analytics_service.invalidate_cache(company_id)
    print(f"Added {len(rows)} demo questions for '{slug}' over the last {args.days} days.")


if __name__ == "__main__":
    main()
