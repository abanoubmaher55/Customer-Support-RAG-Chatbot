"use client";

import { createContext, useContext, type ReactNode } from "react";
import { useKnowledgeBase, type KnowledgeBase } from "../../lib/useKnowledgeBase";

const KnowledgeContext = createContext<KnowledgeBase | null>(null);

/** One knowledge-base state for every admin page, so uploads survive navigation. */
export function KnowledgeProvider({ children }: { children: ReactNode }) {
  const kb = useKnowledgeBase();
  return <KnowledgeContext.Provider value={kb}>{children}</KnowledgeContext.Provider>;
}

export function useKnowledge() {
  const value = useContext(KnowledgeContext);
  if (!value) throw new Error("useKnowledge must be used inside <KnowledgeProvider>.");
  return value;
}
