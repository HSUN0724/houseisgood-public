"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";

type AssistantConversationContextValue = {
  activeConversationId: number | null | undefined;
  revision: number;
  selectConversation: (id: number | null) => void;
  conversationChanged: (id: number) => void;
};

const AssistantConversationContext = createContext<AssistantConversationContextValue>({
  activeConversationId: undefined,
  revision: 0,
  selectConversation: () => undefined,
  conversationChanged: () => undefined,
});

/**
 * Keeps the full assistant page and the layout-level floating assistant on the
 * same conversation while navigating between routes.
 */
export function AssistantConversationProvider({ children }: { children: ReactNode }) {
  // undefined = not initialized yet; null = the user explicitly started a new chat.
  const [activeConversationId, setActiveConversationId] = useState<number | null | undefined>();
  const [revision, setRevision] = useState(0);

  const selectConversation = useCallback((id: number | null) => {
    setActiveConversationId(id);
  }, []);

  const conversationChanged = useCallback((id: number) => {
    setActiveConversationId(id);
    setRevision((current) => current + 1);
  }, []);

  const value = useMemo(
    () => ({ activeConversationId, revision, selectConversation, conversationChanged }),
    [activeConversationId, conversationChanged, revision, selectConversation],
  );

  return (
    <AssistantConversationContext.Provider value={value}>
      {children}
    </AssistantConversationContext.Provider>
  );
}

export function useAssistantConversation() {
  return useContext(AssistantConversationContext);
}
