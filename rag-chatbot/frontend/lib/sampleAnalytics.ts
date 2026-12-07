import type { AnalyticsResponse, FrequentQuestion, TopicClusterReport } from "./types";

/*
 * Placeholder analytics shown while the backend has no /admin/analytics
 * endpoint. The admin UI labels it as sample data wherever it appears.
 */

const QUESTIONS: { q: string; weight: number; answered: number; topic: string }[] = [
  { q: "How do I reset my password?", weight: 30, answered: 0.96, topic: "Account & login" },
  { q: "What is your refund policy?", weight: 24, answered: 0.92, topic: "Billing & refunds" },
  { q: "How can I track my order?", weight: 22, answered: 0.88, topic: "Orders & shipping" },
  { q: "How long does shipping take?", weight: 18, answered: 0.9, topic: "Orders & shipping" },
  { q: "How do I cancel my subscription?", weight: 16, answered: 0.85, topic: "Billing & refunds" },
  { q: "Can I change my delivery address?", weight: 12, answered: 0.74, topic: "Orders & shipping" },
  { q: "How do I update my payment method?", weight: 11, answered: 0.9, topic: "Billing & refunds" },
  { q: "Do you ship internationally?", weight: 9, answered: 0.42, topic: "Orders & shipping" },
  { q: "How do I enable two-factor authentication?", weight: 8, answered: 0.81, topic: "Account & login" },
  { q: "Is there a student discount?", weight: 7, answered: 0.12, topic: "Pricing & plans" },
  { q: "What's the difference between Pro and Team plans?", weight: 7, answered: 0.67, topic: "Pricing & plans" },
  { q: "How do I talk to a human agent?", weight: 6, answered: 0.55, topic: "Contact & support" },
  { q: "Can I export my data?", weight: 5, answered: 0.3, topic: "Product features" },
  { q: "Does the app work offline?", weight: 4, answered: 0.18, topic: "Product features" },
  { q: "What are your support hours?", weight: 4, answered: 0.95, topic: "Contact & support" },
];

const SOURCES = [
  "account-help.pdf",
  "refund-policy.pdf",
  "shipping-faq.md",
  "billing-guide.pdf",
  "plans-and-pricing.md",
  "security-overview.pdf",
  "contact-us.txt",
];

const HOUR_SHAPE = [
  0.15, 0.1, 0.08, 0.06, 0.06, 0.1, 0.22, 0.45, 0.75, 0.95, 1, 0.92, 0.8, 0.86, 0.94, 0.9, 0.82,
  0.7, 0.62, 0.66, 0.6, 0.48, 0.34, 0.22,
];

function rng(seed: number) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function isoDate(date: Date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function buildSampleAnalytics(days: number, now = new Date()): AnalyticsResponse {
  const random = rng(days * 7919);
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());

  const daily = Array.from({ length: days }, (_, index) => {
    const date = new Date(today);
    date.setDate(today.getDate() - (days - 1 - index));
    const weekday = date.getDay();
    const weekendDip = weekday === 0 || weekday === 6 ? 0.62 : 1;
    const growth = 0.75 + (0.35 * index) / Math.max(1, days - 1);
    const questions = Math.round((90 + random() * 40) * weekendDip * growth);
    const unanswered = Math.round(questions * (0.1 + random() * 0.08));
    return { date: isoDate(date), questions, unanswered };
  });

  const totalQuestions = daily.reduce((sum, day) => sum + day.questions, 0);
  const totalUnanswered = daily.reduce((sum, day) => sum + day.unanswered, 0);
  const weightSum = QUESTIONS.reduce((sum, item) => sum + item.weight, 0);

  const counted: FrequentQuestion[] = QUESTIONS.map((item, index) => {
    const count = Math.max(1, Math.round((totalQuestions * 0.62 * item.weight) / weightSum));
    const lastAsked = new Date(now.getTime() - (index * 37 + random() * 90) * 60_000);
    return {
      question: item.q,
      count,
      answered_rate: Math.min(1, Math.max(0, item.answered + (random() - 0.5) * 0.04)),
      last_asked: lastAsked.toISOString(),
    };
  }).sort((a, b) => b.count - a.count);

  const topicTotals = new Map<string, number>();
  QUESTIONS.forEach((item, index) => {
    const count = counted.find((entry) => entry.question === item.q)?.count ?? 0;
    topicTotals.set(item.topic, (topicTotals.get(item.topic) ?? 0) + count + index);
  });

  const shapeSum = HOUR_SHAPE.reduce((sum, value) => sum + value, 0);
  const hourly = HOUR_SHAPE.map((shape) =>
    Math.round((totalQuestions * shape * (0.9 + random() * 0.2)) / shapeSum),
  );

  const sourceWeights = [0.24, 0.21, 0.18, 0.13, 0.1, 0.08, 0.06];
  const citations = Math.round((totalQuestions - totalUnanswered) * 1.6);

  const recent = counted.slice(0, 10).map((item, index) => ({
    question: QUESTIONS[(index * 4) % QUESTIONS.length].q,
    asked_at: new Date(now.getTime() - (index * 11 + random() * 9 + 1) * 60_000).toISOString(),
    answered: random() > 0.18,
    response_ms: Math.round(900 + random() * 2200),
  }));

  return {
    range_days: days,
    summary: {
      total_questions: totalQuestions,
      total_conversations: Math.round(totalQuestions / 2.3),
      answered_questions: totalQuestions - totalUnanswered,
      avg_response_ms: Math.round(1500 + random() * 500),
    },
    daily,
    hourly,
    top_questions: counted.slice(0, 10),
    unanswered_questions: counted
      .filter((item) => item.answered_rate < 0.6)
      .map((item) => ({ ...item, count: Math.max(1, Math.round(item.count * (1 - item.answered_rate))) }))
      .sort((a, b) => b.count - a.count),
    topics: [...topicTotals.entries()]
      .map(([topic, count]) => ({ topic, count }))
      .sort((a, b) => b.count - a.count),
    top_sources: SOURCES.map((filename, index) => ({
      filename,
      citations: Math.round(citations * sourceWeights[index]),
    })),
    recent_questions: recent.map((item) => ({ ...item, conversation_id: null })),
    topic_clusters: sampleTopicClusters(days, random),
  };
}

// Discovered-topic sample: points scattered around a centre per topic, like a 2-D UMAP map.
const SAMPLE_TOPICS = [
  {
    label: "Shipping delays",
    share: 0.34,
    prev: 0.21,
    answered: 0.58,
    at: [0.24, 0.3],
    keywords: ["late", "delivery", "delayed", "tracking"],
    examples: [
      "My order is late, it was supposed to arrive three days ago",
      "Why is my delivery delayed?",
      "Tracking hasn't updated in a week, is my order lost?",
    ],
  },
  {
    label: "Refund status",
    share: 0.18,
    prev: 0.2,
    answered: 0.81,
    at: [0.74, 0.22],
    keywords: ["refund", "money back", "card"],
    examples: ["How long does a refund take?", "My refund was approved two weeks ago and still nothing"],
  },
  {
    label: "Returns & exchanges",
    share: 0.14,
    prev: 0.16,
    answered: 0.9,
    at: [0.8, 0.6],
    keywords: ["return", "exchange", "size"],
    examples: ["How do I return an item?", "I got the wrong size, how do I exchange it?"],
  },
  {
    label: "Login & password",
    share: 0.12,
    prev: 0.14,
    answered: 0.95,
    at: [0.2, 0.76],
    keywords: ["password", "login", "reset"],
    examples: ["The password reset email never arrives", "I can't log in to my account"],
  },
  {
    label: "Payment failures",
    share: 0.1,
    prev: 0.11,
    answered: 0.7,
    at: [0.52, 0.86],
    keywords: ["payment", "charged", "declined"],
    examples: ["I was charged twice for one order", "Why was my payment declined?"],
  },
  {
    label: "Talk to an agent",
    share: 0.06,
    prev: 0.07,
    answered: 0.3,
    at: [0.5, 0.5],
    keywords: ["agent", "human", "phone"],
    examples: ["I want to talk to a real person"],
  },
];

function sampleTopicClusters(days: number, random: () => number): TopicClusterReport {
  const total = 240;
  const noise = 14;
  const shareSum = SAMPLE_TOPICS.reduce((sum, topic) => sum + topic.share, 0);
  const points: TopicClusterReport["points"] = [];

  const topics = SAMPLE_TOPICS.map((topic, id) => {
    const count = Math.round(((total - noise) * topic.share) / shareSum);
    for (let i = 0; i < count; i += 1) {
      const angle = random() * Math.PI * 2;
      const radius = Math.sqrt(random()) * 0.09;
      points.push({
        x: topic.at[0] + Math.cos(angle) * radius,
        y: topic.at[1] + Math.sin(angle) * radius * 0.8,
        topic_id: id,
        question: topic.examples[i % topic.examples.length],
      });
    }
    return {
      id,
      label: topic.label,
      keywords: topic.keywords,
      count,
      share: count / total,
      previous_share: topic.prev,
      answered_rate: topic.answered,
      examples: topic.examples,
      centroid: { x: topic.at[0], y: topic.at[1], topic_id: id, question: topic.label },
    };
  });

  for (let i = 0; i < noise; i += 1) {
    points.push({ x: 0.05 + random() * 0.9, y: 0.05 + random() * 0.9, topic_id: -1, question: "Do you have a store in Alexandria?" });
  }

  const period = days === 7 ? "this week" : `in the last ${days} days`;
  const before = days === 7 ? "the week before" : `the previous ${days} days`;
  return {
    status: "ok",
    method: "hdbscan",
    label_source: "llm",
    message: null,
    insight: `${Math.round(topics[0].share * 100)}% of customer questions ${period} are about Shipping delays, up from 21% ${before}.`,
    question_count: total,
    embedded_count: total,
    noise_count: noise,
    params: { umap_n_neighbors: 15, umap_n_components: 5, hdbscan_min_cluster_size: 7 },
    topics,
    points,
    generated_at: new Date().toISOString(),
  };
}
